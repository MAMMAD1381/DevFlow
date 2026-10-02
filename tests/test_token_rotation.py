"""Refresh-token rotation, revocation, and logout tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import RefreshToken

SIGNUP_URL = "/api/v1/auth/signup"
LOGIN_URL = "/api/v1/auth/login"
REFRESH_URL = "/api/v1/auth/refresh"
LOGOUT_URL = "/api/v1/auth/logout"
LOGOUT_ALL_URL = "/api/v1/auth/logout-all"

NEW_USER = {
    "username": "rotator",
    "email": "rotator@example.com",
    "password": "correct horse battery",
}


async def _registered_tokens(client: AsyncClient) -> dict[str, str]:
    await client.post(SIGNUP_URL, json=NEW_USER)
    response = await client.post(
        LOGIN_URL,
        json={"email": NEW_USER["email"], "password": NEW_USER["password"]},
    )
    return response.json()


@pytest.mark.integration
async def test_refresh_issues_a_new_pair(client: AsyncClient) -> None:
    first = await _registered_tokens(client)

    response = await client.post(
        REFRESH_URL, json={"refresh_token": first["refresh_token"]}
    )

    assert response.status_code == 200
    rotated = response.json()
    assert rotated["access_token"] != first["access_token"]
    # Rotation means the client always receives a new refresh token too.
    assert rotated["refresh_token"] != first["refresh_token"]


@pytest.mark.integration
async def test_reusing_a_rotated_refresh_token_is_rejected(
    client: AsyncClient,
) -> None:
    """Replay of an already-rotated token means theft: everything is revoked."""
    first = await _registered_tokens(client)

    await client.post(REFRESH_URL, json={"refresh_token": first["refresh_token"]})
    replay = await client.post(
        REFRESH_URL, json={"refresh_token": first["refresh_token"]}
    )

    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "token_revoked"


@pytest.mark.integration
async def test_theft_response_also_kills_the_new_token(client: AsyncClient) -> None:
    """After a replay is detected, the token issued to the thief dies too."""
    first = await _registered_tokens(client)
    rotated = (
        await client.post(REFRESH_URL, json={"refresh_token": first["refresh_token"]})
    ).json()

    await client.post(REFRESH_URL, json={"refresh_token": first["refresh_token"]})
    after_detection = await client.post(
        REFRESH_URL,
        json={"refresh_token": rotated["refresh_token"]},
    )

    assert after_detection.status_code == 401


@pytest.mark.integration
async def test_logout_revokes_the_refresh_token(client: AsyncClient) -> None:
    tokens = await _registered_tokens(client)

    logout = await client.post(
        LOGOUT_URL, json={"refresh_token": tokens["refresh_token"]}
    )
    assert logout.status_code == 200

    refresh = await client.post(
        REFRESH_URL,
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh.status_code == 401


@pytest.mark.integration
async def test_logout_twice_is_not_an_error(client: AsyncClient) -> None:
    tokens = await _registered_tokens(client)

    await client.post(LOGOUT_URL, json={"refresh_token": tokens["refresh_token"]})
    second = await client.post(
        LOGOUT_URL,
        json={"refresh_token": tokens["refresh_token"]},
    )

    assert second.status_code == 200


@pytest.mark.integration
async def test_logout_all_requires_authentication(client: AsyncClient) -> None:
    response = await client.post(LOGOUT_ALL_URL)

    assert response.status_code == 401


@pytest.mark.integration
async def test_logout_all_revokes_every_session(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    await client.post(
        LOGIN_URL,
        json={"email": "test@example.com", "password": "correct horse battery"},
    )

    response = await client.post(LOGOUT_ALL_URL, headers=auth_headers)

    assert response.status_code == 200
    assert "Revoked 2 session(s)" in response.json()["detail"]


@pytest.mark.integration
async def test_tokens_are_persisted_by_id_not_by_secret(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    """A database dump must not yield usable refresh tokens."""
    await _registered_tokens(client)

    stored = (await db_session.execute(select(RefreshToken))).scalars().all()

    assert len(stored) == 1
    # A uuid4 hex, never the signed token itself.
    assert len(stored[0].jti) == 32
    assert stored[0].revoked_at is None
