import asyncio
import threading
import time

from app.crud import user as user_crud
from app.database import get_db
from app.main import app
from app.security import password as password_module
from app.service import user as user_service
from tests.conftest import USER_PAYLOAD


async def test_hash_and_verify_async_do_not_block_event_loop(monkeypatch):
    loop_thread_id = threading.get_ident()
    observed_threads: list[int] = []

    real_hash = password_module.hash_password
    real_verify = password_module.verify_password

    def slow_hash(raw: str) -> str:
        observed_threads.append(threading.get_ident())
        time.sleep(0.08)
        return real_hash(raw)

    def slow_verify(raw: str, hashed: str) -> bool:
        observed_threads.append(threading.get_ident())
        time.sleep(0.08)
        return real_verify(raw, hashed)

    monkeypatch.setattr(password_module, "hash_password", slow_hash)
    monkeypatch.setattr(password_module, "verify_password", slow_verify)

    ticks = 0
    done = False

    async def ticker() -> None:
        nonlocal ticks
        while not done:
            await asyncio.sleep(0.01)
            ticks += 1

    ticker_task = asyncio.create_task(ticker())
    try:
        hashed = await password_module.hash_password_async("secret123")
        assert await password_module.verify_password_async("secret123", hashed) is True
        assert await password_module.verify_password_async("wrongpass", hashed) is False
    finally:
        done = True
        await ticker_task

    assert ticks >= 5
    assert len(observed_threads) == 3
    assert all(tid != loop_thread_id for tid in observed_threads)


async def test_signup_and_login_release_db_transaction_before_argon2(
    client, monkeypatch
):
    real_hash_async = password_module.hash_password_async
    real_verify_async = password_module.verify_password_async

    seen_in_tx: list[bool] = []
    override_get_db = app.dependency_overrides[get_db]

    captured_sessions = []

    async def tracked_get_db():
        async for session in override_get_db():
            captured_sessions.append(session)
            yield session

    app.dependency_overrides[get_db] = tracked_get_db

    async def spy_hash_async(raw: str) -> str:
        assert captured_sessions
        seen_in_tx.append(captured_sessions[-1].in_transaction())
        return await real_hash_async(raw)

    async def spy_verify_async(raw: str, hashed: str) -> bool:
        assert captured_sessions
        seen_in_tx.append(captured_sessions[-1].in_transaction())
        return await real_verify_async(raw, hashed)

    monkeypatch.setattr(user_service, "hash_password_async", spy_hash_async)
    monkeypatch.setattr(user_service, "verify_password_async", spy_verify_async)

    signup_resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert signup_resp.status_code == 200

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["email"] == USER_PAYLOAD["email"]

    assert seen_in_tx == [False, False]


async def test_update_password_releases_db_transaction_before_argon2(
    client, auth_headers, monkeypatch
):
    real_hash_async = password_module.hash_password_async
    override_get_db = app.dependency_overrides[get_db]
    captured_sessions = []
    seen_in_tx: list[bool] = []

    async def tracked_get_db():
        async for session in override_get_db():
            captured_sessions.append(session)
            yield session

    app.dependency_overrides[get_db] = tracked_get_db

    async def spy_hash_async(raw: str) -> str:
        assert captured_sessions
        seen_in_tx.append(captured_sessions[-1].in_transaction())
        return await real_hash_async(raw)

    monkeypatch.setattr(user_service, "hash_password_async", spy_hash_async)

    resp = await client.patch(
        "/api/v1/users/me",
        json={"password": "newsecret999"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert seen_in_tx == [False]

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": "newsecret999"},
    )
    assert login_resp.status_code == 200


async def test_login_handles_user_deleted_during_verification(client, monkeypatch):
    signup_resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert signup_resp.status_code == 200

    async def missing_after_verify(db, user_id: int):
        return None

    monkeypatch.setattr(user_crud, "get_user_by_id", missing_after_verify)

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    assert resp.status_code == 401
