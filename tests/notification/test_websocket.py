import asyncio
import inspect

import pytest
from fastapi import FastAPI
from fastapi.routing import APIWebSocketRoute
from fastapi.testclient import TestClient
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

import app.main as main_module
from app.database import Base, get_db
from app.main import app
from app.routes import notification as notification_route
from app.routes.notification import router as notification_router
from app.routes.notification import websocket_notifications
from app.security.jwt import create_access_token, decode_access_token
from app.service.notification import send_notification_to_user
from app.websockets.manager import ConnectionManager
from tests.conftest import (
    USER_PAYLOAD,
    TestSession,
    get_latest_signup_otp,
    signup_and_verify,
)
from tests.conftest import engine as test_engine


class MockWebSocket:
    """Mock WebSocket for testing ConnectionManager without a real connection."""

    def __init__(self):
        self.accepted = False
        self.closed = False
        self.sent_messages = []
        self.close_code = None

    async def accept(self):
        self.accepted = True

    async def send_json(self, message):
        self.sent_messages.append(message)

    async def close(self, code=1000):
        self.closed = True
        self.close_code = code


# --- ConnectionManager tests ---


def test_manager_connect_stores_connection():
    mgr = ConnectionManager()
    ws = MockWebSocket()
    asyncio.run(mgr.connect(ws, user_id=1))
    assert ws.accepted
    assert 1 in mgr.active_connections
    assert ws in mgr.active_connections[1]


def test_manager_disconnect_removes_connection():
    mgr = ConnectionManager()
    ws = MockWebSocket()
    asyncio.run(mgr.connect(ws, user_id=1))
    mgr.disconnect(ws, user_id=1)
    assert 1 not in mgr.active_connections


def test_manager_push_notification_sends_message():
    mgr = ConnectionManager()
    ws = MockWebSocket()
    asyncio.run(mgr.connect(ws, user_id=1))
    asyncio.run(mgr.push_notification(1, {"type": "test", "message": "hello"}))
    assert ws.sent_messages == [{"type": "test", "message": "hello"}]


def test_manager_push_notification_cleans_dead_connection():
    mgr = ConnectionManager()
    ws = MockWebSocket()
    asyncio.run(mgr.connect(ws, user_id=1))

    # Make send_json raise to simulate dead connection
    async def failing_send(message):
        raise Exception("connection dead")

    ws.send_json = failing_send

    asyncio.run(mgr.push_notification(1, {"type": "test"}))
    assert 1 not in mgr.active_connections  # cleaned up


def test_manager_broadcast_notification():
    mgr = ConnectionManager()
    ws1 = MockWebSocket()
    ws2 = MockWebSocket()
    asyncio.run(mgr.connect(ws1, user_id=1))
    asyncio.run(mgr.connect(ws2, user_id=2))
    asyncio.run(mgr.broadcast_notification({"type": "alert", "message": "hi"}))
    assert ws1.sent_messages == [{"type": "alert", "message": "hi"}]
    assert ws2.sent_messages == [{"type": "alert", "message": "hi"}]


# --- JWT auth tests ---


def test_decode_access_token_valid():
    token = create_access_token(sub=42)
    user_id = decode_access_token(token)
    assert user_id == 42


def test_decode_access_token_invalid():
    user_id = decode_access_token("invalid.token.string")
    assert user_id is None


# --- Service layer test ---


def test_send_notification_to_user_calls_manager():
    # Use a fresh manager instance to avoid cross-test contamination
    from app.websockets.manager import ConnectionManager

    test_mgr = ConnectionManager()
    ws = MockWebSocket()
    asyncio.run(test_mgr.connect(ws, user_id=7))

    asyncio.run(
        send_notification_to_user(test_mgr, 7, {"type": "test", "message": "hi"})
    )
    assert ws.sent_messages == [{"type": "test", "message": "hi"}]


# --- Route-level auth tests (HTTP, not WebSocket) ---


def test_route_imports():
    """Verify the notification route module can be imported."""
    from app.routes.notification import router

    assert router is not None


def test_websocket_notifications_does_not_depend_on_get_db():
    assert "db" not in inspect.signature(websocket_notifications).parameters

    ws_routes = [
        r
        for r in notification_router.routes
        if isinstance(r, APIWebSocketRoute) and r.path == "/ws/notifications"
    ]
    assert len(ws_routes) == 1
    dep_calls = [dep.call for dep in ws_routes[0].dependant.dependencies]
    assert get_db not in dep_calls


def test_websocket_invalid_token_closes_without_calling_get_db():
    test_app = FastAPI()
    test_app.state.manager = ConnectionManager()
    test_app.include_router(notification_router)

    async def fail_if_called():
        raise AssertionError("get_db should not be called by /ws/notifications")

    test_app.dependency_overrides[get_db] = fail_if_called

    with TestClient(test_app) as client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/ws/notifications") as ws:
                ws.send_json({"type": "auth", "token": "invalid"})
                ws.receive_json()

    assert exc_info.value.code == 4001


def test_manager_push_notification_iterates_snapshot_on_concurrent_disconnect():
    mgr = ConnectionManager()
    ws1 = MockWebSocket()
    ws2 = MockWebSocket()
    asyncio.run(mgr.connect(ws1, user_id=1))
    asyncio.run(mgr.connect(ws2, user_id=1))

    async def disconnect_during_send(message):
        mgr.disconnect(ws1, user_id=1)

    ws1.send_json = disconnect_during_send

    asyncio.run(mgr.push_notification(1, {"type": "alert"}))
    assert ws2.sent_messages == [{"type": "alert"}]
    assert mgr.active_connections == {1: [ws2]}


def test_manager_disconnect_user_closes_all_sockets():
    mgr = ConnectionManager()
    ws1 = MockWebSocket()
    ws2 = MockWebSocket()
    ws3 = MockWebSocket()
    asyncio.run(mgr.connect(ws1, user_id=1))
    asyncio.run(mgr.connect(ws2, user_id=1))
    asyncio.run(mgr.connect(ws3, user_id=2))

    asyncio.run(mgr.disconnect_user(1, code=4001))

    assert ws1.closed and ws1.close_code == 4001
    assert ws2.closed and ws2.close_code == 4001
    assert 1 not in mgr.active_connections
    assert not ws3.closed
    assert mgr.active_connections == {2: [ws3]}


def test_manager_connect_enforces_per_user_cap():
    mgr = ConnectionManager(max_connections_per_user=2)
    ws1 = MockWebSocket()
    ws2 = MockWebSocket()
    ws3 = MockWebSocket()

    assert asyncio.run(mgr.connect(ws1, user_id=1)) is True
    assert asyncio.run(mgr.connect(ws2, user_id=1)) is True
    assert asyncio.run(mgr.connect(ws3, user_id=1)) is False
    assert ws3.closed is True
    assert ws3.close_code == 4008
    assert mgr.active_connections == {1: [ws1, ws2]}


def test_websocket_missing_user_rejected_with_4001(monkeypatch):
    async def missing_user(user_id: int) -> bool:
        return False

    monkeypatch.setattr(notification_route, "_user_exists", missing_user)

    test_app = FastAPI()
    test_app.state.manager = ConnectionManager()
    test_app.include_router(notification_router)

    token = create_access_token(sub=999999)
    with TestClient(test_app) as client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/ws/notifications") as ws:
                ws.send_json({"type": "auth", "token": token})
                ws.receive_json()

    assert exc_info.value.code == 4001


def test_websocket_auth_timeout_and_invalid_first_frame_close_with_4001(monkeypatch):
    monkeypatch.setattr(notification_route.settings, "ws_auth_timeout", 0.05)

    test_app = FastAPI()
    test_app.state.manager = ConnectionManager()
    test_app.include_router(notification_router)

    with TestClient(test_app) as client:
        with pytest.raises(WebSocketDisconnect) as exc_timeout:
            with client.websocket_connect("/ws/notifications") as ws:
                ws.receive_json()
        assert exc_timeout.value.code == 4001

        with pytest.raises(WebSocketDisconnect) as exc_bad_type:
            with client.websocket_connect("/ws/notifications") as ws:
                ws.send_json({"type": "ping"})
                ws.receive_json()
        assert exc_bad_type.value.code == 4001


async def test_user_exists_queries_database(client, monkeypatch):
    resp = await signup_and_verify(client, USER_PAYLOAD)
    assert resp.status_code == 200
    user_id = resp.json()["user"]["id"]

    monkeypatch.setattr(notification_route, "SessionLocal", TestSession)
    assert await notification_route._user_exists(user_id) is True
    assert await notification_route._user_exists(999999) is False


async def test_delete_user_closes_active_websockets(client, auth_headers):
    me_resp = await client.get("/api/v1/users/me", headers=auth_headers)
    assert me_resp.status_code == 200
    user_id = me_resp.json()["id"]

    previous_manager = getattr(app.state, "manager", None)
    mgr = ConnectionManager()
    app.state.manager = mgr
    ws = MockWebSocket()
    await mgr.connect(ws, user_id)

    try:
        del_resp = await client.delete("/api/v1/users/me", headers=auth_headers)
        assert del_resp.status_code == 204
    finally:
        app.state.manager = previous_manager

    assert ws.closed is True
    assert ws.close_code == 4001
    assert user_id not in mgr.active_connections


def test_websocket_heartbeat_pings_idle_client_and_closes_on_pong_timeout(
    monkeypatch,
):
    async def existing_user(user_id: int) -> bool:
        return True

    monkeypatch.setattr(notification_route, "_user_exists", existing_user)
    monkeypatch.setattr(notification_route.settings, "ping_interval", 0.05)
    monkeypatch.setattr(notification_route.settings, "pong_timeout", 0.05)

    test_app = FastAPI()
    test_app.state.manager = ConnectionManager()
    test_app.include_router(notification_router)

    token = create_access_token(sub=42)
    with TestClient(test_app) as client:
        with client.websocket_connect("/ws/notifications") as ws:
            ws.send_json({"type": "auth", "token": token})
            ping_msg = ws.receive_json()
            assert ping_msg == {"type": "ping"}

            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 1001

    assert 42 not in test_app.state.manager.active_connections


def test_websocket_heartbeat_stays_open_when_client_responds_with_pong(
    monkeypatch,
):
    async def existing_user(user_id: int) -> bool:
        return True

    monkeypatch.setattr(notification_route, "_user_exists", existing_user)
    monkeypatch.setattr(notification_route.settings, "ping_interval", 0.05)
    monkeypatch.setattr(notification_route.settings, "pong_timeout", 0.08)

    test_app = FastAPI()
    test_app.state.manager = ConnectionManager()
    test_app.include_router(notification_router)

    token = create_access_token(sub=42)
    with TestClient(test_app) as client:
        with client.websocket_connect("/ws/notifications") as ws:
            ws.send_json({"type": "auth", "token": token})
            assert ws.receive_json() == {"type": "ping"}
            ws.send_json({"type": "pong"})
            assert ws.receive_json() == {"type": "ping"}


def test_websocket_route_enforces_per_user_cap_with_4008(monkeypatch):
    async def existing_user(user_id: int) -> bool:
        return True

    monkeypatch.setattr(notification_route, "_user_exists", existing_user)

    mgr = ConnectionManager(max_connections_per_user=1)
    asyncio.run(mgr.connect(MockWebSocket(), user_id=42))

    test_app = FastAPI()
    test_app.state.manager = mgr
    test_app.include_router(notification_router)

    token = create_access_token(sub=42)
    with TestClient(test_app) as client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/ws/notifications") as ws:
                ws.send_json({"type": "auth", "token": token})
                ws.receive_json()

    assert exc_info.value.code == 4008
    assert len(mgr.active_connections[42]) == 1


def test_websocket_connect_rate_limit_closes_with_4008(monkeypatch):
    async def existing_user(user_id: int) -> bool:
        return True

    monkeypatch.setattr(notification_route, "_user_exists", existing_user)
    monkeypatch.setattr(notification_route.settings, "rate_limit_enabled", True)
    monkeypatch.setattr(notification_route.settings, "rate_limit_ws_requests", 2)
    monkeypatch.setattr(notification_route.settings, "rate_limit_ws_window", 60)

    test_app = FastAPI()
    test_app.state.manager = ConnectionManager()
    test_app.include_router(notification_router)

    token = create_access_token(sub=42)
    with TestClient(test_app) as client:
        for _ in range(2):
            with client.websocket_connect("/ws/notifications") as ws:
                ws.send_json({"type": "auth", "token": token})
                ws.close()

        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/ws/notifications"):
                pass

    assert exc_info.value.code == 4008


def test_websocket_real_app_integration_with_postgres(monkeypatch):
    async def _reset_db() -> None:
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
            await conn.run_sync(Base.metadata.create_all)

    async def _noop(*args, **kwargs) -> None:
        return None

    async def _override_get_db():
        async with TestSession() as session:
            yield session

    async def _wait_for_connection(mgr: ConnectionManager, uid: int) -> None:
        for _ in range(100):
            if uid in mgr.active_connections:
                return
            await asyncio.sleep(0.01)
        raise AssertionError(f"user {uid} did not register on ConnectionManager")

    asyncio.run(_reset_db())

    monkeypatch.setattr(main_module, "init_redis", _noop)
    monkeypatch.setattr(main_module, "close_redis", _noop)
    monkeypatch.setattr(main_module, "_seed_initial_admin", _noop)
    monkeypatch.setattr(main_module, "consume_job_completed", _noop)
    monkeypatch.setattr(notification_route, "SessionLocal", TestSession)
    app.dependency_overrides[get_db] = _override_get_db

    try:
        with TestClient(app) as ws_client:
            init_signup = ws_client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
            assert init_signup.status_code == 202
            otp_code = ws_client.portal.call(
                get_latest_signup_otp, USER_PAYLOAD["email"]
            )
            signup = ws_client.post(
                "/api/v1/auth/signup/verify",
                json={"email": USER_PAYLOAD["email"], "code": otp_code},
            )
            assert signup.status_code == 200
            data = signup.json()
            user_id = data["user"]["id"]
            access_token = data["access_token"]

            with ws_client.websocket_connect("/ws/notifications") as ws:
                ws.send_json({"type": "auth", "token": access_token})
                ws_client.portal.call(_wait_for_connection, app.state.manager, user_id)
                assert user_id in app.state.manager.active_connections

                ws_client.portal.call(
                    app.state.manager.push_notification,
                    user_id,
                    {"type": "welcome_email", "message": "Welcome!"},
                )
                assert ws.receive_json() == {
                    "type": "welcome_email",
                    "message": "Welcome!",
                }

            ws_client.portal.call(asyncio.sleep, 0.02)
            assert user_id not in app.state.manager.active_connections

            unknown_token = create_access_token(sub=999999)
            with pytest.raises(WebSocketDisconnect) as exc_info:
                with ws_client.websocket_connect("/ws/notifications") as ws:
                    ws.send_json({"type": "auth", "token": unknown_token})
                    ws.receive_json()
            assert exc_info.value.code == 4001
    finally:
        app.dependency_overrides.clear()
