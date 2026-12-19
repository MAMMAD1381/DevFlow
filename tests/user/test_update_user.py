from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app
from app.redis import get_redis
from app.service import auth as auth_service
from tests.conftest import (
    USER_PAYLOAD,
    get_latest_email_change_otp,
    get_latest_phone_otp,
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


async def test_phone_send_otp_uses_profile_phone_and_verify_marks_verified(
    client, auth_headers
):
    send_resp = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={},
        headers=auth_headers,
    )
    assert send_resp.status_code == 202
    assert send_resp.json()["expires_in"] == settings.otp_expire_minutes * 60

    me_before = await client.get("/api/v1/users/me", headers=auth_headers)
    assert me_before.status_code == 200
    assert me_before.json()["phone"] == USER_PAYLOAD["phone"]
    assert me_before.json()["phone_verified"] is False

    code = await get_latest_phone_otp(USER_PAYLOAD["phone"])
    verify_resp = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": code},
        headers=auth_headers,
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["phone"] == USER_PAYLOAD["phone"]
    assert verify_resp.json()["phone_verified"] is True

    # Reusing the same code fails
    reused = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": code},
        headers=auth_headers,
    )
    assert reused.status_code == 400

    # Requesting another OTP for the already-verified current phone fails
    already_verified = await client.post(
        "/api/v1/users/me/phone/send-otp",
        headers=auth_headers,
    )
    assert already_verified.status_code == 400


async def test_phone_send_otp_custom_phone_and_verify_updates_phone(
    client, auth_headers
):
    new_phone = "09120001122"
    send_resp = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": new_phone},
        headers=auth_headers,
    )
    assert send_resp.status_code == 202

    # Phone remains unchanged until OTP verification succeeds
    me_before = await client.get("/api/v1/users/me", headers=auth_headers)
    assert me_before.json()["phone"] == USER_PAYLOAD["phone"]
    assert me_before.json()["phone_verified"] is False

    code = await get_latest_phone_otp(new_phone)
    verify_resp = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": code},
        headers=auth_headers,
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["phone"] == new_phone
    assert verify_resp.json()["phone_verified"] is True


async def test_phone_send_otp_missing_and_duplicate_collisions(client, auth_headers):
    # Remove phone from current user first
    clear_resp = await client.patch(
        "/api/v1/users/me", json={"phone": None}, headers=auth_headers
    )
    assert clear_resp.status_code == 200

    missing_resp = await client.post(
        "/api/v1/users/me/phone/send-otp",
        headers=auth_headers,
    )
    assert missing_resp.status_code == 400

    second_signup = await signup_and_verify(client, SECOND_USER_PAYLOAD)
    assert second_signup.status_code == 200

    dup_resp = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": SECOND_USER_PAYLOAD["phone"]},
        headers=auth_headers,
    )
    assert dup_resp.status_code == 409

    # Race check: two users request same unowned number; first verifies first
    contested_phone = "09128887766"
    second_headers = {"Authorization": f"Bearer {second_signup.json()['access_token']}"}

    send_first = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": contested_phone},
        headers=second_headers,
    )
    assert send_first.status_code == 202
    code_first = await get_latest_phone_otp(contested_phone)

    # Clear per-phone cooldown to simulate overlapping OTP issuance before commit
    redis = get_redis()
    assert redis is not None
    await redis.delete(f"otp_cooldown:phone_number:{contested_phone}")

    send_second = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": contested_phone},
        headers=auth_headers,
    )
    assert send_second.status_code == 202
    code_second = await get_latest_phone_otp(contested_phone)

    win_resp = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": code_first},
        headers=second_headers,
    )
    assert win_resp.status_code == 200

    lose_resp = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": code_second},
        headers=auth_headers,
    )
    assert lose_resp.status_code == 409


async def test_phone_cooldown_lockout_and_expiry(client, auth_headers):
    target_phone = "09125554433"
    first = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": target_phone},
        headers=auth_headers,
    )
    assert first.status_code == 202

    too_soon = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": target_phone},
        headers=auth_headers,
    )
    assert too_soon.status_code == 429
    assert "retry-after" in too_soon.headers

    real_code = await get_latest_phone_otp(target_phone)
    wrong_code = "000000" if real_code != "000000" else "111111"
    for _ in range(settings.otp_max_attempts):
        bad = await client.post(
            "/api/v1/users/me/phone/verify",
            json={"code": wrong_code},
            headers=auth_headers,
        )
        assert bad.status_code == 400

    after_lockout = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": real_code},
        headers=auth_headers,
    )
    assert after_lockout.status_code == 400

    me = await client.get("/api/v1/users/me", headers=auth_headers)
    user_id = me.json()["id"]
    redis = get_redis()
    assert redis is not None
    await redis.delete(
        f"otp_cooldown:phone:{user_id}",
        f"otp_cooldown:phone_number:{target_phone}",
    )

    resend = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": target_phone},
        headers=auth_headers,
    )
    assert resend.status_code == 202
    fresh_code = await get_latest_phone_otp(target_phone)
    await redis.delete(f"phone_verify:{user_id}")

    expired = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": fresh_code},
        headers=auth_headers,
    )
    assert expired.status_code == 400


async def test_phone_sms_rate_limits_per_user_and_per_phone(
    client, auth_headers, second_auth_headers, monkeypatch
):
    monkeypatch.setattr(settings, "sms_rate_limit_per_user", 2)
    monkeypatch.setattr(settings, "sms_rate_limit_per_phone", 5)

    me = await client.get("/api/v1/users/me", headers=auth_headers)
    user_id = me.json()["id"]
    redis = get_redis()
    assert redis is not None

    for idx, phone in enumerate(["09120000001", "09120000002"], start=1):
        resp = await client.post(
            "/api/v1/users/me/phone/send-otp",
            json={"phone": phone},
            headers=auth_headers,
        )
        assert resp.status_code == 202, f"unexpected status on request {idx}"
        await redis.delete(f"otp_cooldown:phone:{user_id}")

    user_limited = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": "09120000003"},
        headers=auth_headers,
    )
    assert user_limited.status_code == 429
    assert "retry-after" in user_limited.headers

    # Reset user rate limit and verify per-phone sliding window across distinct users
    await redis.delete(f"rl:sms:user:{user_id}")
    monkeypatch.setattr(settings, "sms_rate_limit_per_user", 10)
    monkeypatch.setattr(settings, "sms_rate_limit_per_phone", 2)

    shared_phone = "09127776655"
    r1 = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": shared_phone},
        headers=auth_headers,
    )
    assert r1.status_code == 202
    await redis.delete(f"otp_cooldown:phone_number:{shared_phone}")

    r2 = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": shared_phone},
        headers=second_auth_headers,
    )
    assert r2.status_code == 202
    await redis.delete(f"otp_cooldown:phone:{user_id}")
    await redis.delete(f"otp_cooldown:phone_number:{shared_phone}")

    phone_limited = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": shared_phone},
        headers=auth_headers,
    )
    assert phone_limited.status_code == 429
    assert "retry-after" in phone_limited.headers


async def test_patch_phone_resets_phone_verified_unless_unchanged(client, auth_headers):
    send_resp = await client.post(
        "/api/v1/users/me/phone/send-otp",
        headers=auth_headers,
    )
    assert send_resp.status_code == 202
    code = await get_latest_phone_otp(USER_PAYLOAD["phone"])
    verify_resp = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": code},
        headers=auth_headers,
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["phone_verified"] is True

    # Sending same phone or unrelated profile fields keeps phone_verified=True
    same_phone_resp = await client.patch(
        "/api/v1/users/me",
        json={"username": "ali_verified", "phone": USER_PAYLOAD["phone"]},
        headers=auth_headers,
    )
    assert same_phone_resp.status_code == 200
    assert same_phone_resp.json()["phone_verified"] is True

    # Changing to another phone resets phone_verified=False
    changed_resp = await client.patch(
        "/api/v1/users/me",
        json={"phone": "09121112233"},
        headers=auth_headers,
    )
    assert changed_resp.status_code == 200
    assert changed_resp.json()["phone"] == "09121112233"
    assert changed_resp.json()["phone_verified"] is False

    # Re-verify new phone and then clear phone to null -> resets phone_verified=False
    send_new = await client.post(
        "/api/v1/users/me/phone/send-otp",
        headers=auth_headers,
    )
    assert send_new.status_code == 202
    new_code = await get_latest_phone_otp("09121112233")
    verify_new = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": new_code},
        headers=auth_headers,
    )
    assert verify_new.status_code == 200
    assert verify_new.json()["phone_verified"] is True

    cleared_resp = await client.patch(
        "/api/v1/users/me",
        json={"phone": None},
        headers=auth_headers,
    )
    assert cleared_resp.status_code == 200
    assert cleared_resp.json()["phone"] is None
    assert cleared_resp.json()["phone_verified"] is False


async def test_phone_verification_requires_auth(client):
    send_resp = await client.post(
        "/api/v1/users/me/phone/send-otp",
        json={"phone": "09123456789"},
    )
    assert send_resp.status_code == 401

    verify_resp = await client.post(
        "/api/v1/users/me/phone/verify",
        json={"code": "123456"},
    )
    assert verify_resp.status_code == 401
