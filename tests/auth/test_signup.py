from sqlalchemy import select

from app.config import settings
from app.crud.user import create_user, get_user_by_email
from app.models.job import Job
from app.redis import _redis_state, get_redis
from app.security.password import hash_password
from tests.conftest import (
    USER_PAYLOAD,
    TestSession,
    get_latest_signup_otp,
    signup_and_verify,
)


async def test_signup_sends_otp_without_creating_user(client):
    resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)

    assert resp.status_code == 202
    body = resp.json()
    assert body["email"] == USER_PAYLOAD["email"]
    assert body["expires_in"] == settings.otp_expire_minutes * 60
    assert body["resend_after"] == settings.otp_resend_cooldown_seconds

    async with TestSession() as session:
        user = await get_user_by_email(session, email=USER_PAYLOAD["email"])
        jobs = (
            (
                await session.execute(
                    select(Job).where(Job.type == "send_signup_verification_email")
                )
            )
            .scalars()
            .all()
        )

    assert user is None
    assert len(jobs) == 1


async def test_valid_signup_and_verify(client):
    resp = await signup_and_verify(client, USER_PAYLOAD)

    assert resp.status_code == 200
    assert resp.json()["access_token"]
    assert resp.json()["refresh_token"]
    data = resp.json()["user"]
    assert data["username"] == "ali"
    assert data["email"] == "ali@example.com"
    assert data["email_verified"] is True
    assert data["phone"] == "09123456789"
    assert data["role"] == "user"
    assert "password_hash" not in data
    assert "id" in data


async def test_signup_without_phone(client):
    payload = {**USER_PAYLOAD, "phone": None}

    resp = await signup_and_verify(client, payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["phone"] is None


async def test_signup_omitting_phone_field(client):
    payload = {k: v for k, v in USER_PAYLOAD.items() if k != "phone"}

    resp = await signup_and_verify(client, payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["phone"] is None


async def test_signup_with_bad_phone(client):
    payload = {**USER_PAYLOAD, "phone": "123"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_duplicate_email(client):
    await signup_and_verify(client, USER_PAYLOAD)
    second = {**USER_PAYLOAD, "username": "reza"}

    resp = await client.post("/api/v1/auth/signup", json=second)

    assert resp.status_code == 409


async def test_duplicate_username(client):
    await signup_and_verify(client, USER_PAYLOAD)
    second = {**USER_PAYLOAD, "email": "reza@example.com"}

    resp = await client.post("/api/v1/auth/signup", json=second)

    assert resp.status_code == 409


async def test_duplicate_phone(client):
    await signup_and_verify(client, USER_PAYLOAD)
    second = {**USER_PAYLOAD, "email": "reza@example.com", "username": "reza"}

    resp = await client.post("/api/v1/auth/signup", json=second)

    assert resp.status_code == 409


async def test_pending_username_and_phone_reserved_until_verified(client):
    first = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert first.status_code == 202

    same_username = await client.post(
        "/api/v1/auth/signup",
        json={**USER_PAYLOAD, "email": "other@example.com", "phone": "09120001122"},
    )
    assert same_username.status_code == 409

    same_phone = await client.post(
        "/api/v1/auth/signup",
        json={**USER_PAYLOAD, "email": "other2@example.com", "username": "other2"},
    )
    assert same_phone.status_code == 409


async def test_role_cannot_be_injected(client):
    payload = {**USER_PAYLOAD, "role": "admin"}

    resp = await signup_and_verify(client, payload)

    assert resp.status_code == 200
    assert resp.json()["user"]["role"] == "user"


async def test_invalid_email(client):
    payload = {**USER_PAYLOAD, "email": "not-an-email"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_missing_username(client):
    payload = {k: v for k, v in USER_PAYLOAD.items() if k != "username"}

    resp = await client.post("/api/v1/auth/signup", json=payload)

    assert resp.status_code == 422


async def test_password_is_hashed_in_db(client):
    await signup_and_verify(client, USER_PAYLOAD)

    async with TestSession() as session:
        user = await get_user_by_email(session, email=USER_PAYLOAD["email"])

    assert user is not None
    assert user.password_hash != "secret123"
    assert "secret123" not in user.password_hash


async def test_signup_short_password_rejected(client):
    payload = {**USER_PAYLOAD, "password": "short"}
    resp = await client.post("/api/v1/auth/signup", json=payload)
    assert resp.status_code == 422


async def test_signup_race_condition_duplicate_returns_409(client, monkeypatch):
    from app.crud import user as user_crud

    first = await signup_and_verify(client, USER_PAYLOAD)
    assert first.status_code == 200

    async def _bypass_precheck(db, email: str):
        return None

    monkeypatch.setattr(user_crud, "get_user_by_email", _bypass_precheck)

    raced_signup = await client.post(
        "/api/v1/auth/signup",
        json={**USER_PAYLOAD, "username": "reza", "phone": "09129998877"},
    )
    assert raced_signup.status_code == 202
    code = await get_latest_signup_otp(USER_PAYLOAD["email"])
    raced_verify = await client.post(
        "/api/v1/auth/signup/verify",
        json={"email": USER_PAYLOAD["email"], "code": code},
    )
    assert raced_verify.status_code == 409


async def test_signup_blank_username_rejected(client):
    resp = await client.post(
        "/api/v1/auth/signup", json={**USER_PAYLOAD, "username": "   "}
    )
    assert resp.status_code == 422


async def test_signup_too_long_username_rejected(client):
    resp = await client.post(
        "/api/v1/auth/signup", json={**USER_PAYLOAD, "username": "a" * 51}
    )
    assert resp.status_code == 422


async def test_signup_too_long_email_rejected(client):
    long_email = f"{'a' * 245}@example.com"  # 257 chars > 255
    resp = await client.post(
        "/api/v1/auth/signup", json={**USER_PAYLOAD, "email": long_email}
    )
    assert resp.status_code == 422


async def test_signup_verify_invalid_reused_expired_and_lockout(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert resp.status_code == 202
    real_code = await get_latest_signup_otp(USER_PAYLOAD["email"])
    wrong_code = "000000" if real_code != "000000" else "111111"

    # Max attempts invalidates pending signup and releases username reservation
    for _ in range(settings.otp_max_attempts):
        bad = await client.post(
            "/api/v1/auth/signup/verify",
            json={"email": USER_PAYLOAD["email"], "code": wrong_code},
        )
        assert bad.status_code == 400

    # Even the previously valid code no longer works after lockout
    after_lockout = await client.post(
        "/api/v1/auth/signup/verify",
        json={"email": USER_PAYLOAD["email"], "code": real_code},
    )
    assert after_lockout.status_code == 400

    # Another user can now claim the released username once cooldown is cleared
    redis = get_redis()
    assert redis is not None
    await redis.delete(f"otp_cooldown:signup:{USER_PAYLOAD['email'].lower()}")

    second = await signup_and_verify(client, USER_PAYLOAD)
    assert second.status_code == 200

    # Reusing the OTP after successful signup fails
    reused_code = await get_latest_signup_otp(USER_PAYLOAD["email"])
    reused = await client.post(
        "/api/v1/auth/signup/verify",
        json={"email": USER_PAYLOAD["email"], "code": reused_code},
    )
    assert reused.status_code == 400


async def test_signup_verify_expired_otp_fails(client):
    resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert resp.status_code == 202
    code = await get_latest_signup_otp(USER_PAYLOAD["email"])

    redis = get_redis()
    assert redis is not None
    await redis.delete(f"pending_signup:{USER_PAYLOAD['email'].lower()}")

    expired = await client.post(
        "/api/v1/auth/signup/verify",
        json={"email": USER_PAYLOAD["email"], "code": code},
    )
    assert expired.status_code == 400


async def test_signup_resend_cooldown_and_invalidates_old_code(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    first = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert first.status_code == 202
    first_code = await get_latest_signup_otp(USER_PAYLOAD["email"])

    too_soon = await client.post(
        "/api/v1/auth/signup/resend", json={"email": USER_PAYLOAD["email"]}
    )
    assert too_soon.status_code == 429
    assert "retry-after" in too_soon.headers

    redis = get_redis()
    assert redis is not None
    await redis.delete(f"otp_cooldown:signup:{USER_PAYLOAD['email'].lower()}")

    resent = await client.post(
        "/api/v1/auth/signup/resend", json={"email": USER_PAYLOAD["email"]}
    )
    assert resent.status_code == 202
    new_code = await get_latest_signup_otp(USER_PAYLOAD["email"])

    if new_code != first_code:
        old_attempt = await client.post(
            "/api/v1/auth/signup/verify",
            json={"email": USER_PAYLOAD["email"], "code": first_code},
        )
        assert old_attempt.status_code == 400

    ok = await client.post(
        "/api/v1/auth/signup/verify",
        json={"email": USER_PAYLOAD["email"], "code": new_code},
    )
    assert ok.status_code == 200


async def test_unverified_db_user_blocked_from_login(client):
    async with TestSession() as session:
        await create_user(
            session,
            username="unverified",
            role="user",
            email="unverified@example.com",
            phone=None,
            password_hash=hash_password("secret123"),
            email_verified=False,
        )

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "unverified@example.com", "password": "secret123"},
    )
    assert resp.status_code == 403


async def test_signup_fails_closed_when_redis_unavailable(client, monkeypatch):
    monkeypatch.setitem(_redis_state, "client", None)

    async def _no_redis():
        return None

    import app.service.otp as otp_module

    monkeypatch.setattr(otp_module, "ensure_redis", _no_redis)
    resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    assert resp.status_code == 503
