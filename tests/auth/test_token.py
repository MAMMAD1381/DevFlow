from datetime import UTC, datetime, timedelta

import jwt

from app.security.jwt import (
    ALGORITHM,
    SECRET_KEY,
    create_access_token,
    decode_access_token,
)
from tests.conftest import USER_PAYLOAD, TestSession, signup_and_verify


async def test_signup_returns_token(client):
    resp = await signup_and_verify(client, USER_PAYLOAD)

    assert resp.status_code == 200
    assert resp.json()["access_token"]  # non-empty string


async def test_me_with_valid_token(client, token):
    resp = await client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert resp.status_code == 200
    assert resp.json()["email"] == USER_PAYLOAD["email"]
    assert "password_hash" not in resp.json()


async def test_me_without_token(client):
    resp = await client.get("/api/v1/users/me")

    assert resp.status_code == 401


async def test_me_with_garbage_token(client):
    resp = await client.get(
        "/api/v1/users/me", headers={"Authorization": "Bearer not-a-real-token"}
    )

    assert resp.status_code == 401


async def test_expired_token(client, token):
    from app.crud.user import get_user_by_email

    async with TestSession() as session:
        user = await get_user_by_email(session, email=USER_PAYLOAD["email"])

    expired = create_access_token(sub=user.id, expires_delta=timedelta(seconds=-1))
    resp = await client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {expired}"}
    )

    assert resp.status_code == 401


async def test_tampered_token(client, token):
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    resp = await client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {tampered}"}
    )

    assert resp.status_code == 401


async def test_me_returns_full_profile(client, token):
    resp = await client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == USER_PAYLOAD["username"]
    assert data["phone"] == USER_PAYLOAD["phone"]
    assert data["role"] == "user"


async def test_malformed_jwt_sub_returns_none_and_401(client):
    exp = datetime.now(UTC) + timedelta(minutes=5)
    missing_sub = jwt.encode({"exp": exp}, SECRET_KEY, algorithm=ALGORITHM)
    non_int_sub = jwt.encode(
        {"sub": "not-an-int", "exp": exp}, SECRET_KEY, algorithm=ALGORITHM
    )
    null_sub = jwt.encode({"sub": None, "exp": exp}, SECRET_KEY, algorithm=ALGORITHM)

    assert decode_access_token(missing_sub) is None
    assert decode_access_token(non_int_sub) is None
    assert decode_access_token(null_sub) is None

    for bad_token in (missing_sub, non_int_sub, null_sub):
        resp = await client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {bad_token}"}
        )
        assert resp.status_code == 401
