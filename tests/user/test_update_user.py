from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app
from app.redis import get_redis
from app.service import auth as auth_service
from tests.conftest import (
    USER_PAYLOAD,
    get_latest_email_change_otp,
    signup_and_verify,
)

SECOND_USER_PAYLOAD = {
    "username": "reza",
    "email": "reza@example.com",
    "password": "secret456",
    "phone": "09129998877",
}


async def test_update_username(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me", json={"username": "newname"}, headers=auth_headers
    )

    assert resp.status_code == 200
    assert resp.json()["username"] == "newname"


async def test_update_phone(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me", json={"phone": "09121112233"}, headers=auth_headers
    )

    assert resp.status_code == 200
    assert resp.json()["phone"] == "09121112233"


async def test_update_password_then_login_with_new_one(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me", json={"password": "newpass456"}, headers=auth_headers
    )
    assert resp.status_code == 200

    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": "newpass456"},
    )
    assert new_login.status_code == 200
    assert new_login.json()["access_token"]

    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    assert old_login.status_code == 401


async def test_update_with_empty_body_changes_nothing(client, auth_headers):
    resp = await client.patch("/api/v1/users/me", json={}, headers=auth_headers)
    assert resp.status_code == 200

    me = await client.get("/api/v1/users/me", headers=auth_headers)
    data = me.json()
    assert data["username"] == USER_PAYLOAD["username"]
    assert data["phone"] == USER_PAYLOAD["phone"]


async def test_update_without_token(client):
    resp = await client.patch("/api/v1/users/me", json={"username": "hacker"})

    assert resp.status_code == 401


async def test_update_with_bad_phone(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me", json={"phone": "12345"}, headers=auth_headers
    )

    assert resp.status_code == 422


async def test_update_to_duplicate_username(client, auth_headers):
    await signup_and_verify(client, SECOND_USER_PAYLOAD)

    resp = await client.patch(
        "/api/v1/users/me",
        json={"username": SECOND_USER_PAYLOAD["username"]},
        headers=auth_headers,
    )

    assert resp.status_code == 409


async def test_update_to_duplicate_phone(client, auth_headers):
    await signup_and_verify(client, SECOND_USER_PAYLOAD)

    resp = await client.patch(
        "/api/v1/users/me",
        json={"phone": SECOND_USER_PAYLOAD["phone"]},
        headers=auth_headers,
    )

    assert resp.status_code == 409


async def test_update_own_username_again_is_not_a_conflict(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me",
        json={"username": USER_PAYLOAD["username"]},
        headers=auth_headers,
    )

    assert resp.status_code == 200
    assert resp.json()["username"] == USER_PAYLOAD["username"]


async def test_update_password_short_rejected(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me",
        json={"password": "short"},
        headers=auth_headers,
    )
    assert resp.status_code == 422


async def test_clear_phone_with_explicit_null(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me", json={"phone": None}, headers=auth_headers
    )
    assert resp.status_code == 200
    assert resp.json()["phone"] is None

    me = await client.get("/api/v1/users/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["phone"] is None


async def test_update_blank_username_rejected(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me", json={"username": "   "}, headers=auth_headers
    )
    assert resp.status_code == 422


async def test_update_too_long_username_rejected(client, auth_headers):
    resp = await client.patch(
        "/api/v1/users/me", json={"username": "a" * 51}, headers=auth_headers
    )
    assert resp.status_code == 422


async def test_update_explicit_null_username_and_password_rejected(
    client, auth_headers
):
    resp_user = await client.patch(
        "/api/v1/users/me", json={"username": None}, headers=auth_headers
    )
    assert resp_user.status_code == 422

    resp_pw = await client.patch(
        "/api/v1/users/me", json={"password": None}, headers=auth_headers
    )
    assert resp_pw.status_code == 422


def test_user_response_allows_non_standard_stored_phone():
    from datetime import UTC, datetime

    from app.schemas.user import UserResponse

    res = UserResponse(
        id=1,
        username="ali",
        email="ali@example.com",
        created_at=datetime.now(UTC),
        phone="+1-555-0100",
        role="user",
    )
    assert res.phone == "+1-555-0100"


async def test_password_change_revokes_existing_refresh_tokens(client):
    signup_resp = await signup_and_verify(client, USER_PAYLOAD)
    assert signup_resp.status_code == 200
    tokens = signup_resp.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    old_refresh = tokens["refresh_token"]

    patch_resp = await client.patch(
        "/api/v1/users/me", json={"password": "newpass456"}, headers=headers
    )
    assert patch_resp.status_code == 200

    refresh_resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert refresh_resp.status_code == 401


async def test_password_change_rolls_back_when_revocation_fails(client, monkeypatch):
    signup_resp = await signup_and_verify(client, USER_PAYLOAD)
    assert signup_resp.status_code == 200
    tokens = signup_resp.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    old_refresh = tokens["refresh_token"]

    async def fail_revoke(*args, **kwargs):
        raise RuntimeError("revocation failed")

    monkeypatch.setattr(auth_service, "revoke_all_for_user", fail_revoke)

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as no_raise_client:
        patch_resp = await no_raise_client.patch(
            "/api/v1/users/me", json={"password": "newpass456"}, headers=headers
        )
    assert patch_resp.status_code == 500

    # Password change must not have persisted
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": "newpass456"},
    )
    assert new_login.status_code == 401

    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    assert old_login.status_code == 200

    # Existing refresh token was not revoked either
    refresh_resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert refresh_resp.status_code == 200


async def test_change_email_send_otp_and_verify_updates_email(client, auth_headers):
    new_email = "ali.new@example.com"
    send_resp = await client.post(
        "/api/v1/users/me/email/send-otp",
        json={"new_email": new_email},
        headers=auth_headers,
    )
    assert send_resp.status_code == 202
    assert send_resp.json()["expires_in"] == settings.otp_expire_minutes * 60

    # Email remains unchanged until OTP verification succeeds
    me_before = await client.get("/api/v1/users/me", headers=auth_headers)
    assert me_before.status_code == 200
    assert me_before.json()["email"] == USER_PAYLOAD["email"]

    code = await get_latest_email_change_otp(new_email)
    verify_resp = await client.post(
        "/api/v1/users/me/email/verify",
        json={"code": code},
        headers=auth_headers,
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["email"] == new_email
    assert verify_resp.json()["email_verified"] is True

    # Reusing the same code fails
    reused = await client.post(
        "/api/v1/users/me/email/verify",
        json={"code": code},
        headers=auth_headers,
    )
    assert reused.status_code == 400

    # Login now works with the new verified email and fails with the old one
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": new_email, "password": USER_PAYLOAD["password"]},
    )
    assert new_login.status_code == 200
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    assert old_login.status_code == 401


async def test_change_email_same_and_duplicate_rejected(client, auth_headers):
    same_resp = await client.post(
        "/api/v1/users/me/email/send-otp",
        json={"new_email": USER_PAYLOAD["email"]},
        headers=auth_headers,
    )
    assert same_resp.status_code == 400

    await signup_and_verify(client, SECOND_USER_PAYLOAD)
    dup_resp = await client.post(
        "/api/v1/users/me/email/send-otp",
        json={"new_email": SECOND_USER_PAYLOAD["email"]},
        headers=auth_headers,
    )
    assert dup_resp.status_code == 409


async def test_change_email_cooldown_lockout_and_expiry(client, auth_headers):
    new_email = "ali.locked@example.com"
    first = await client.post(
        "/api/v1/users/me/email/send-otp",
        json={"new_email": new_email},
        headers=auth_headers,
    )
    assert first.status_code == 202

    too_soon = await client.post(
        "/api/v1/users/me/email/send-otp",
        json={"new_email": new_email},
        headers=auth_headers,
    )
    assert too_soon.status_code == 429
    assert "retry-after" in too_soon.headers

    real_code = await get_latest_email_change_otp(new_email)
    wrong_code = "000000" if real_code != "000000" else "111111"
    for _ in range(settings.otp_max_attempts):
        bad = await client.post(
            "/api/v1/users/me/email/verify",
            json={"code": wrong_code},
            headers=auth_headers,
        )
        assert bad.status_code == 400

    after_lockout = await client.post(
        "/api/v1/users/me/email/verify",
        json={"code": real_code},
        headers=auth_headers,
    )
    assert after_lockout.status_code == 400

    # Clear cooldown and verify expired Redis state returns 400
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    user_id = me.json()["id"]
    redis = get_redis()
    assert redis is not None
    await redis.delete(f"otp_cooldown:email_change:{user_id}")

    resend = await client.post(
        "/api/v1/users/me/email/send-otp",
        json={"new_email": new_email},
        headers=auth_headers,
    )
    assert resend.status_code == 202
    fresh_code = await get_latest_email_change_otp(new_email)
    await redis.delete(f"email_change:{user_id}")

    expired = await client.post(
        "/api/v1/users/me/email/verify",
        json={"code": fresh_code},
        headers=auth_headers,
    )
    assert expired.status_code == 400


async def test_change_email_requires_auth(client):
    send_resp = await client.post(
        "/api/v1/users/me/email/send-otp",
        json={"new_email": "someone@example.com"},
    )
    assert send_resp.status_code == 401

    verify_resp = await client.post(
        "/api/v1/users/me/email/verify",
        json={"code": "123456"},
    )
    assert verify_resp.status_code == 401
