import asyncio

from app.security.jwt import create_access_token, decode_access_token
from app.service.notification import send_notification_to_user
from app.websockets.manager import ConnectionManager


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

    # Temporarily replace the global manager
    import app.service.notification as notif_module
    original_manager = notif_module.manager
    notif_module.manager = test_mgr
    try:
        asyncio.run(send_notification_to_user(7, {"type": "test", "message": "hi"}))
        assert ws.sent_messages == [{"type": "test", "message": "hi"}]
    finally:
        notif_module.manager = original_manager


# --- Route-level auth tests (HTTP, not WebSocket) ---

def test_route_imports():
    """Verify the notification route module can be imported."""
    from app.routes.notification import router
    assert router is not None
