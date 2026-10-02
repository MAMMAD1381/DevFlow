"""JWT issuing and verification.

The asymmetry that matters: :func:`create_access_token` raises nothing, while
:func:`decode_access_token` raises a single exception type on *any* failure
(expired, tampered, wrong key, wrong token type). Callers handle one error
instead of a pile of PyJWT-specific ones.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal, TypedDict
from uuid import uuid4

import jwt

from app.core.config import settings
from app.exceptions.auth import ExpiredTokenError, InvalidTokenError

TokenType = Literal["access", "refresh"]


class TokenPayload(TypedDict):
    """Claims carried by every token we issue."""

    # RFC 7519 requires "sub" to be a string. PyJWT 2.10+ rejects an integer
    # outright, so it is encoded as str() and converted back on decode.
    sub: str
    type: TokenType
    jti: str
    iat: int
    exp: int


def _build_payload(
    user_id: int,
    token_type: TokenType,
    expires_delta: timedelta,
) -> TokenPayload:
    now = datetime.now(UTC)
    return {
        "sub": str(user_id),
        "type": token_type,
        # Unique per token: lets a single refresh token be revoked by id.
        "jti": uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }


def create_access_token(
    user_id: int,
    expires_delta: timedelta | None = None,
) -> str:
    """Issue a short-lived token for API authorization."""
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    return _encode(_build_payload(user_id, "access", delta))


def create_refresh_token(
    user_id: int,
    expires_delta: timedelta | None = None,
) -> str:
    """Issue a long-lived token that is exchanged, never sent as a bearer."""
    delta = expires_delta or timedelta(days=settings.refresh_token_expire_days)
    return _encode(_build_payload(user_id, "refresh", delta))


def _encode(payload: TokenPayload) -> str:
    return jwt.encode(
        dict(payload),
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify an access token and return its claims with ``sub`` as an int.

    Raises:
        ExpiredTokenError: signature was valid but ``exp`` has passed.
        InvalidTokenError: bad signature, malformed token, wrong token type,
            or a ``sub`` claim that is not a numeric string.
    """
    payload = _decode(token)

    if payload.get("type") != "access":
        # A refresh token presented as a bearer credential.
        raise InvalidTokenError()

    _require_int_subject(payload)
    return {**payload, "sub": int(payload["sub"])}


def decode_refresh_token(token: str) -> dict[str, Any]:
    """Verify a refresh token and return its claims with ``sub`` as an int."""
    payload = _decode(token)

    if payload.get("type") != "refresh":
        raise InvalidTokenError()

    _require_int_subject(payload)
    return {**payload, "sub": int(payload["sub"])}


def _require_int_subject(payload: dict[str, Any]) -> None:
    """``sub`` must be a numeric string, per RFC 7519 plus our own contract."""
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.isdigit():
        raise InvalidTokenError()


def _decode(token: str) -> dict[str, Any]:
    """Shared verification: signature, algorithm, and expiry."""
    try:
        return jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise ExpiredTokenError() from exc
    except jwt.InvalidTokenError as exc:
        # Covers bad signature, malformed token, wrong algorithm, missing claims.
        raise InvalidTokenError() from exc
