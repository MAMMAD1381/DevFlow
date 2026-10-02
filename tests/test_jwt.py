"""Unit tests for JWT issuing and verification.

These are the tests that would have caught the original ``decode_access_token``
stub, which returned ``None`` and crashed on the first authenticated request.
"""

from datetime import timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings
from app.exceptions.auth import ExpiredTokenError, InvalidTokenError
from app.security.jwt import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
)

USER_ID = 42


def test_access_token_round_trip() -> None:
    token = create_access_token(USER_ID)
    claims = decode_access_token(token)

    assert claims["sub"] == USER_ID
    assert claims["type"] == "access"
    # Each token gets its own id so it can be revoked individually.
    assert claims["jti"]


def test_each_token_gets_a_unique_jti() -> None:
    jtis = {decode_access_token(create_access_token(USER_ID))["jti"] for _ in range(10)}
    assert len(jtis) == 10


def test_expired_access_token_raises_expired() -> None:
    token = create_access_token(USER_ID, expires_delta=timedelta(seconds=-1))

    with pytest.raises(ExpiredTokenError):
        decode_access_token(token)


def test_token_signed_with_wrong_key_is_rejected() -> None:
    forged = jwt.encode(
        # RFC 7519: sub must be a string even in a forged token.
        {"sub": str(USER_ID), "type": "access", "exp": 9999999999, "iat": 0},
        "a-completely-different-secret-value-here",
        algorithm="HS256",
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(forged)


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token("not-a-real-token")


def test_tampered_payload_is_rejected() -> None:
    """Editing the claims must invalidate the signature."""
    token = create_access_token(USER_ID)
    header, payload, signature = token.split(".")

    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{header}.{payload}x.{signature}")


def test_refresh_token_cannot_be_used_as_bearer() -> None:
    """The two token types must not be interchangeable."""
    refresh = create_refresh_token(USER_ID)

    with pytest.raises(InvalidTokenError):
        decode_access_token(refresh)


def test_access_token_cannot_be_used_to_refresh() -> None:
    access = create_access_token(USER_ID)

    with pytest.raises(InvalidTokenError):
        decode_refresh_token(access)


def test_refresh_token_round_trip() -> None:
    claims = decode_refresh_token(create_refresh_token(USER_ID))

    assert claims["sub"] == USER_ID
    assert claims["type"] == "refresh"


def test_non_numeric_subject_is_rejected() -> None:
    """A well-signed token whose subject is not a user id must not pass."""
    not_a_user = jwt.encode(
        {"sub": "admin", "type": "access", "exp": 9999999999, "iat": 0},
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(InvalidTokenError):
        decode_access_token(not_a_user)


@pytest.mark.integration
async def test_protected_route_rejects_missing_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/users/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


@pytest.mark.integration
async def test_protected_route_rejects_garbage_token(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer nonsense"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


@pytest.mark.integration
async def test_protected_route_accepts_valid_token(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.get("/api/v1/users/me", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["email"] == "test@example.com"
