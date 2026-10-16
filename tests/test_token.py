import pytest
from datetime import timedelta
from tests.conftest import TestSession, VALID_PAYLOAD
from app.security.jwt import create_access_token

@pytest.fixture
async def token(client):
    resp = await client.post("/auth/signup", json=VALID_PAYLOAD)
    return resp.json()["access_token"]

@pytest.fixture
async def auth_headers(client):
    await client.post("/auth/signup", json=VALID_PAYLOAD)
    resp = await client.post(
        "/auth/login",
        json={"email": VALID_PAYLOAD["email"], "password": VALID_PAYLOAD["password"]},
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_signup_returns_token(client):
    resp = await client.post("/auth/signup", json=VALID_PAYLOAD)

    assert resp.status_code == 200
    assert resp.json()["access_token"]  # non-empty string


async def test_me_with_valid_token(client, token):
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert resp.status_code == 200
    assert resp.json()["email"] == VALID_PAYLOAD["email"]
    assert "password_hash" not in resp.json()


async def test_me_without_token(client):
    resp = await client.get("/auth/me")

    assert resp.status_code == 401


async def test_me_with_garbage_token(client):
    resp = await client.get(
        "/auth/me", headers={"Authorization": "Bearer not-a-real-token"}
    )

    assert resp.status_code == 401

async def test_expired_token(client, token):
    from app.crud.user import get_user_by_email

    async with TestSession() as session:
        user = await get_user_by_email(session, email=VALID_PAYLOAD["email"])

    expired = create_access_token(sub=user.id, expires_delta=timedelta(seconds=-1))
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})

    assert resp.status_code == 401


async def test_tampered_token(client, token):
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {tampered}"})

    assert resp.status_code == 401


async def test_me_returns_full_profile(client, token):
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == VALID_PAYLOAD["username"]
    assert data["phone"] == VALID_PAYLOAD["phone"]
    assert data["role"] == "user"
