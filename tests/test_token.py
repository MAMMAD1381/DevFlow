import pytest
from tests.conftest import TestSession, VALID_PAYLOAD

@pytest.fixture
async def token(client):
    resp = await client.post("/auth/signup", json=VALID_PAYLOAD)
    return resp.json()["access_token"]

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
