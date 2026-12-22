import json
from unittest.mock import AsyncMock

from sqlalchemy import select

from app import worker
from app.config import settings
from app.crud import user as user_crud
from app.main import app
from app.models.job import Job
from app.redis import get_redis
from app.security.password import hash_password
from app.websockets.manager import ConnectionManager
from tests.conftest import (
    USER_PAYLOAD,
    TestSession,
    get_latest_otp,
    signup_and_verify,
)


async def test_forgot_password_unknown_email_returns_uniform_200(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    await signup_and_verify(client, USER_PAYLOAD)

    known_resp = await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": USER_PAYLOAD["email"]},
    )
    unknown_resp = await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": "nobody@example.com"},
    )

    assert known_resp.status_code == 200
    assert unknown_resp.status_code == 200
    assert known_resp.json() == unknown_resp.json()

    async with TestSession() as session:
        jobs = (
            (
                await session.execute(
                    select(Job).where(Job.type == "send_password_reset_email")
                )
            )
            .scalars()
            .all()
        )
        assert len(jobs) == 1
        assert json.loads(jobs[0].payload)["email"] == USER_PAYLOAD["email"]

    redis = get_redis()
    assert redis is not None
    assert await redis.get("password_reset:nobody@example.com") is None
    raw_known = await redis.get(f"password_reset:{USER_PAYLOAD['email'].lower()}")
    assert raw_known is not None
    code = await get_latest_otp("send_password_reset_email", USER_PAYLOAD["email"])
    assert code not in raw_known


async def test_forgot_password_cooldown_suppresses_silently_without_leaking_429(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    await signup_and_verify(client, USER_PAYLOAD)

    first = await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": USER_PAYLOAD["email"]},
    )
    second = await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": USER_PAYLOAD["email"]},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()

    async with TestSession() as session:
        jobs = (
            (
                await session.execute(
                    select(Job).where(Job.type == "send_password_reset_email")
                )
            )
            .scalars()
            .all()
        )
        assert len(jobs) == 1


async def test_forgot_password_unverified_email_returns_uniform_200_without_job(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    async with TestSession() as session:
        await user_crud.create_user(
            session,
            username="unverified_user",
            role="user",
            email="unverified@example.com",
            phone=None,
            password_hash=hash_password("oldpassword123"),
            email_verified=False,
        )

    resp = await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": "unverified@example.com"},
    )
    assert resp.status_code == 200

    async with TestSession() as session:
        jobs = (
            (
                await session.execute(
                    select(Job).where(Job.type == "send_password_reset_email")
                )
            )
            .scalars()
            .all()
        )
        assert jobs == []


async def test_reset_password_updates_password_and_revokes_tokens_and_websockets(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    signup_resp = await signup_and_verify(client, USER_PAYLOAD)
    assert signup_resp.status_code == 200
    user_id = signup_resp.json()["user"]["id"]
    old_refresh = signup_resp.json()["refresh_token"]

    manager = ConnectionManager()
    fake_ws = AsyncMock()
    await manager.connect(fake_ws, user_id)
    assert user_id in manager.active_connections
    monkeypatch.setattr(app.state, "manager", manager, raising=False)

    forgot_resp = await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": USER_PAYLOAD["email"]},
    )
    assert forgot_resp.status_code == 200
    code = await get_latest_otp("send_password_reset_email", USER_PAYLOAD["email"])

    reset_resp = await client.post(
        "/api/v1/auth/password/reset",
        json={
            "email": USER_PAYLOAD["email"],
            "code": code,
            "new_password": "BrandNewPassword123",
        },
    )
    assert reset_resp.status_code == 204

    # Active WebSocket disconnected with code 4001
    fake_ws.close.assert_awaited_once_with(code=4001)
    assert user_id not in manager.active_connections

    # Old refresh token revoked
    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": old_refresh},
    )
    assert refresh_resp.status_code == 401

    # Old password fails, new password succeeds
    old_login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": USER_PAYLOAD["email"],
            "password": USER_PAYLOAD["password"],
        },
    )
    assert old_login.status_code == 401

    new_login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": USER_PAYLOAD["email"],
            "password": "BrandNewPassword123",
        },
    )
    assert new_login.status_code == 200

    # Code cannot be reused
    reuse_resp = await client.post(
        "/api/v1/auth/password/reset",
        json={
            "email": USER_PAYLOAD["email"],
            "code": code,
            "new_password": "AnotherPassword123",
        },
    )
    assert reuse_resp.status_code == 400


async def test_reset_password_enables_local_login_for_oauth_only_user(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    async with TestSession() as session:
        await user_crud.create_user(
            session,
            username="oauth_only",
            role="user",
            email="oauthonly@example.com",
            phone=None,
            password_hash=None,
            email_verified=True,
        )

    forgot_resp = await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": "oauthonly@example.com"},
    )
    assert forgot_resp.status_code == 200
    code = await get_latest_otp("send_password_reset_email", "oauthonly@example.com")

    reset_resp = await client.post(
        "/api/v1/auth/password/reset",
        json={
            "email": "oauthonly@example.com",
            "code": code,
            "new_password": "FirstLocalPassword123",
        },
    )
    assert reset_resp.status_code == 204

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "oauthonly@example.com",
            "password": "FirstLocalPassword123",
        },
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["user"]["has_password"] is True


async def test_reset_password_expired_and_max_attempts_lockout(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "otp_max_attempts", 3)
    await signup_and_verify(client, USER_PAYLOAD)

    # Expired / missing code
    missing_resp = await client.post(
        "/api/v1/auth/password/reset",
        json={
            "email": USER_PAYLOAD["email"],
            "code": "123456",
            "new_password": "ValidPassword123",
        },
    )
    assert missing_resp.status_code == 400

    await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": USER_PAYLOAD["email"]},
    )
    real_code = await get_latest_otp("send_password_reset_email", USER_PAYLOAD["email"])
    wrong_code = "000000" if real_code != "000000" else "999999"

    for _ in range(3):
        bad_resp = await client.post(
            "/api/v1/auth/password/reset",
            json={
                "email": USER_PAYLOAD["email"],
                "code": wrong_code,
                "new_password": "ValidPassword123",
            },
        )
        assert bad_resp.status_code == 400

    # State deleted after max attempts: real code no longer works
    locked_resp = await client.post(
        "/api/v1/auth/password/reset",
        json={
            "email": USER_PAYLOAD["email"],
            "code": real_code,
            "new_password": "ValidPassword123",
        },
    )
    assert locked_resp.status_code == 400


async def test_worker_processes_password_reset_email_and_redacts_code(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    await signup_and_verify(client, USER_PAYLOAD)
    await client.post(
        "/api/v1/auth/password/forgot",
        json={"email": USER_PAYLOAD["email"]},
    )

    send_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(worker, "send_password_reset_email", send_mock)

    async with TestSession() as session:
        job = (
            await session.execute(
                select(Job).where(Job.type == "send_password_reset_email")
            )
        ).scalar_one()
        raw_code = json.loads(job.payload)["code"]

        acked = await worker.process_job(session, {"job_id": str(job.id)})
        assert acked is True

        await session.refresh(job)
        assert job.status == "succeeded"
        assert json.loads(job.payload)["code"] == "[REDACTED]"

    send_mock.assert_awaited_once_with(
        USER_PAYLOAD["email"],
        USER_PAYLOAD["username"],
        raw_code,
        settings.otp_expire_minutes,
    )
