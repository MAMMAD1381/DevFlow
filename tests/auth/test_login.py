import pytest

from tests.conftest import USER_PAYLOAD, signup_and_verify


@pytest.fixture
async def registered_user(client):
    resp = await signup_and_verify(client, USER_PAYLOAD)
    assert resp.status_code == 200
    return USER_PAYLOAD


async def test_login_success(client, registered_user):
    resp = await client.post("/api/v1/auth/login", json=registered_user)

    assert resp.status_code == 200
    data = resp.json()["user"]
    assert "id" in data
    assert data["username"] == USER_PAYLOAD["username"]
    assert data["email"] == USER_PAYLOAD["email"]
    assert "created_at" in data
    assert data["phone"] == USER_PAYLOAD["phone"]
    assert data["role"] == "user"
    assert "password" not in data
    assert "password_hash" not in data


async def test_login_wrong_password(client, registered_user):
    payload = {**registered_user, "password": "wrongpass"}

    resp = await client.post("/api/v1/auth/login", json=payload)

    assert resp.status_code == 401


async def test_login_unknown_email(client, registered_user):
    payload = {**registered_user, "email": "nobody@example.com"}

    resp = await client.post("/api/v1/auth/login", json=payload)

    assert resp.status_code == 401


async def test_login_invalid_email_format(client, registered_user):
    payload = {**registered_user, "email": "not-an-email"}

    resp = await client.post("/api/v1/auth/login", json=payload)

    assert resp.status_code == 422


async def test_login_missing_password(client, registered_user):
    payload = {k: v for k, v in registered_user.items() if k != "password"}

    resp = await client.post("/api/v1/auth/login", json=payload)

    assert resp.status_code == 422


async def test_login_error_does_not_leak(client, registered_user):
    wrong_pass = await client.post(
        "/api/v1/auth/login", json={**registered_user, "password": "wrongpass"}
    )
    unknown_email = await client.post(
        "/api/v1/auth/login", json={**registered_user, "email": "nobody@example.com"}
    )

    assert wrong_pass.status_code == unknown_email.status_code == 401
    assert wrong_pass.json() == unknown_email.json()


async def test_login_returns_token(client, registered_user):
    resp = await client.post("/api/v1/auth/login", json=registered_user)

    assert resp.status_code == 200
    assert resp.json()["access_token"]
    assert resp.json()["token_type"] == "bearer"
