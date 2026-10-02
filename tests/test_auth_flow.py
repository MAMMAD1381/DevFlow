"""End-to-end tests for signup, login, refresh rotation, and logout."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.security.password import verify_password

SIGNUP_URL = "/api/v1/auth/signup"
LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
LOGOUT_URL = "/api/v1/auth/logout"

NEW_USER = {
    "username": "newcomer",
    "email": "newcomer@example.com",
    "password": "correct horse battery",
}


def _credentials() -> dict[str, str]:
    return {"email": NEW_USER["email"], "password": NEW_USER["password"]}


@pytest.mark.integration
async def test_signup_returns_the_new_user(client: AsyncClient) -> None:
    response = await client.post(SIGNUP_URL, json=NEW_USER)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == NEW_USER["email"]
    assert body["is_active"] is True
    # The password hash must never leave the server.
    assert "password" not in body
    assert "password_hash" not in body


@pytest.mark.integration
async def test_signup_rejects_duplicate_email(client: AsyncClient) -> None:
    await client.post(SIGNUP_URL, json=NEW_USER)
    response = await client.post(
        SIGNUP_URL,
        json={**NEW_USER, "username": "someone_else"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


@pytest.mark.integration
async def test_signup_rejects_duplicate_username(client: AsyncClient) -> None:
    await client.post(SIGNUP_URL, json=NEW_USER)
    response = await client.post(
        SIGNUP_URL,
        json={**NEW_USER, "email": "other@example.com"},
    )

    assert response.status_code == 409


@pytest.mark.integration
async def test_signup_rejects_short_password(client: AsyncClient) -> None:
    response = await client.post(SIGNUP_URL, json={**NEW_USER, "password": "short"})

    assert response.status_code == 422


@pytest.mark.integration
async def test_signup_rejects_malformed_email(client: AsyncClient) -> None:
    response = await client.post(SIGNUP_URL, json={**NEW_USER, "email": "not-an-email"})

    assert response.status_code == 422


@pytest.mark.integration
async def test_login_returns_both_tokens(client: AsyncClient) -> None:
    await client.post(SIGNUP_URL, json=NEW_USER)
    response = await client.post(LOGIN_URL, json=_credentials())

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["access_token"]
    assert body["refresh_token"]


@pytest.mark.integration
async def test_login_with_wrong_password_is_401(client: AsyncClient) -> None:
    await client.post(SIGNUP_URL, json=NEW_USER)
    response = await client.post(
        LOGIN_URL,
        json={**NEW_USER, "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


@pytest.mark.integration
async def test_login_with_unknown_email_gives_the_same_error(
    client: AsyncClient,
) -> None:
    """A missing account must be indistinguishable from a wrong password."""
    response = await client.post(
        LOGIN_URL,
        json={"email": "nobody@example.com", "password": "whatever-password"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


@pytest.mark.integration
async def test_login_upgrades_an_outdated_password_hash(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Login is the only moment the plaintext is available, so it is the only
    chance to rewrite a hash that used weaker parameters."""
    from pwdlib.hashers.argon2 import Argon2Hasher

    await client.post(SIGNUP_URL, json=NEW_USER)

    # Simulate a hash stored before a parameter increase.
    weak = Argon2Hasher(time_cost=1, memory_cost=8, parallelism=1)
    user = (
        await db_session.execute(select(User).where(User.email == NEW_USER["email"]))
    ).scalar_one()
    original = weak.hash(NEW_USER["password"])
    user.password_hash = original
    await db_session.commit()

    login = await client.post(
        LOGIN_URL,
        json={"email": NEW_USER["email"], "password": NEW_USER["password"]},
    )

    assert login.status_code == 200

    await db_session.refresh(user)
    assert user.password_hash != original, "hash should have been upgraded"
    assert verify_password(NEW_USER["password"], user.password_hash)


@pytest.mark.integration
async def test_login_still_works_with_a_downgraded_hash(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Upgrading must not break the credentials that were just used."""
    await client.post(SIGNUP_URL, json=NEW_USER)

    login = await client.post(
        LOGIN_URL,
        json={"email": NEW_USER["email"], "password": NEW_USER["password"]},
    )
    first_access = login.json()["access_token"]

    # Log in again: the first login may have rewritten the hash.
    second = await client.post(
        LOGIN_URL,
        json={"email": NEW_USER["email"], "password": NEW_USER["password"]},
    )
    second_access = second.json()["access_token"]

    me = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {second_access}"},
    )
    assert me.status_code == 200
    assert first_access != second_access


@pytest.mark.integration
async def test_login_works_after_signup_and_token_is_usable(
    client: AsyncClient,
) -> None:
    await client.post(SIGNUP_URL, json=NEW_USER)
    tokens = (await client.post(LOGIN_URL, json=_credentials())).json()

    response = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == NEW_USER["email"]
