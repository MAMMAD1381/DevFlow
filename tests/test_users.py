"""Tests for the /users endpoints and the shared error envelope."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User

ME_URL = "/api/v1/users/me"


@pytest.mark.integration
async def test_update_email(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.patch(
        ME_URL,
        json={"email": "renamed@example.com"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["email"] == "renamed@example.com"


@pytest.mark.integration
async def test_partial_update_leaves_other_fields_alone(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """exclude_unset matters: sending only email must not blank the username."""
    response = await client.patch(
        ME_URL,
        json={"email": "still-mine@example.com"},
        headers=auth_headers,
    )

    body = response.json()
    assert body["username"] == "testuser"
    assert body["email"] == "still-mine@example.com"


@pytest.mark.integration
async def test_update_to_an_email_someone_else_owns_is_409(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    from app.schemas.user import UserCreate
    from app.services import auth as auth_service

    await auth_service.signup(
        db_session,
        UserCreate(
            username="someone",
            email="taken@example.com",
            password="correct horse battery",
        ),
    )

    response = await client.patch(
        ME_URL,
        json={"email": "taken@example.com"},
        headers=auth_headers,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


@pytest.mark.integration
async def test_update_rejects_short_password(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.patch(
        ME_URL,
        json={"password": "short"},
        headers=auth_headers,
    )

    assert response.status_code == 422


@pytest.mark.integration
async def test_get_user_by_id(
    client: AsyncClient,
    auth_headers: dict[str, str],
    user: User,
) -> None:
    response = await client.get(f"/api/v1/users/{user.id}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["id"] == user.id


@pytest.mark.integration
async def test_get_unknown_user_is_404(client: AsyncClient) -> None:
    response = await client.get("/api/v1/users/999999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.integration
async def test_delete_account(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.delete(ME_URL, headers=auth_headers)

    assert response.status_code == 200

    # The token pointed at a user that no longer exists.
    after = await client.get(ME_URL, headers=auth_headers)
    assert after.status_code == 401


@pytest.mark.integration
async def test_error_envelope_shape(client: AsyncClient) -> None:
    """Every failure returns the same keys so clients can branch uniformly."""
    response = await client.get(ME_URL)

    assert response.status_code == 401
    error = response.json()["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert error["request_id"]


@pytest.mark.integration
async def test_response_carries_a_request_id_header(client: AsyncClient) -> None:
    response = await client.get(ME_URL)

    assert "X-Request-ID" in response.headers


@pytest.mark.integration
async def test_client_supplied_request_id_is_preserved(client: AsyncClient) -> None:
    """A trace id set at the edge should survive into the app's logs."""
    response = await client.get(ME_URL, headers={"X-Request-ID": "trace-abc-123"})

    assert response.headers["X-Request-ID"] == "trace-abc-123"
    assert response.json()["error"]["request_id"] == "trace-abc-123"
