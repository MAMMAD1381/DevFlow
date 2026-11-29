import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.crud import refresh_token as refresh_crud
from app.crud import user as user_crud
from app.exceptions.auth import InvalidCredentialsError
from app.models.user import User
from app.security.jwt import (
    create_access_token,
    create_refresh_token,
    hash_refresh_token,
)

logger = logging.getLogger(__name__)

REFRESH_TOKEN_EXPIRE_DAYS = settings.refresh_token_expire_days


async def issue_tokens(db: AsyncSession, user: User) -> dict:
    """Issue a new access + refresh token pair for a user.

    Creates a new token family. Called on signup and login.
    """
    access_token = create_access_token(sub=user.id)

    raw_refresh = create_refresh_token()
    token_hash = hash_refresh_token(raw_refresh)
    family_id = uuid.uuid4().hex
    expires_at = datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

    await refresh_crud.create_refresh_token(
        db,
        user_id=user.id,
        token_hash=token_hash,
        family_id=family_id,
        expires_at=expires_at,
    )

    logger.info("issued tokens", extra={"user_id": user.id, "family_id": family_id})

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "user": user,
    }


async def refresh_tokens(db: AsyncSession, raw_refresh_token: str) -> dict:
    """Validate a refresh token, rotate it, and issue a new token pair.

    Reuse detection: if a revoked token is presented, the entire
    family is revoked and an error is raised.
    """
    token_hash = hash_refresh_token(raw_refresh_token)
    stored = await refresh_crud.get_refresh_token_by_hash(
        db, token_hash, for_update=True
    )

    if stored is None:
        logger.warning("refresh token not found")
        raise InvalidCredentialsError("invalid refresh token")

    user_id = stored.user_id
    family_id = stored.family_id
    now = datetime.now(UTC)

    stored_expires = stored.expires_at
    if stored_expires.tzinfo is None:
        stored_expires = stored_expires.replace(tzinfo=UTC)

    if stored_expires < now:
        logger.warning("refresh token expired", extra={"user_id": user_id})
        raise InvalidCredentialsError("refresh token expired")

    if stored.revoked_at is not None:
        # REUSE DETECTED — someone is using a token that was already rotated
        logger.warning(
            "refresh token reuse detected — revoking entire family",
            extra={"user_id": user_id, "family_id": family_id},
        )
        await refresh_crud.revoke_family_refresh_token(db, family_id)
        raise InvalidCredentialsError("refresh token reused")

    # Valid token — rotate
    new_raw = create_refresh_token()
    new_hash = hash_refresh_token(new_raw)
    new_expires = now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

    rotated = await refresh_crud.rotate_refresh_token(
        db,
        old_token=stored,
        new_token_hash=new_hash,
        family_id=family_id,
        expires_at=new_expires,
    )
    if rotated is None:
        logger.warning(
            "refresh token reuse detected — revoking entire family",
            extra={"user_id": user_id, "family_id": family_id},
        )
        await refresh_crud.revoke_family_refresh_token(db, family_id)
        raise InvalidCredentialsError("refresh token reused")

    user = await user_crud.get_user_by_id(db, user_id=user_id)
    if user is None:
        logger.error("user not found during refresh", extra={"user_id": user_id})
        raise InvalidCredentialsError("user not found")

    access_token = create_access_token(sub=user.id)

    logger.info("refreshed tokens", extra={"user_id": user.id, "family_id": family_id})

    return {
        "access_token": access_token,
        "refresh_token": new_raw,
        "token_type": "bearer",
        "user": user,
    }


async def logout(db: AsyncSession, raw_refresh_token: str) -> None:
    """Revoke a single refresh token (single-device logout).

    Idempotent — if the token doesn't exist or is already revoked,
    this silently succeeds.
    """
    token_hash = hash_refresh_token(raw_refresh_token)
    stored = await refresh_crud.get_refresh_token_by_hash(db, token_hash)

    if stored is not None and stored.revoked_at is None:
        await refresh_crud.revoke_refresh_token(db, stored.id)
        logger.info(
            "logged out",
            extra={"user_id": stored.user_id, "family_id": stored.family_id},
        )
    else:
        logger.debug("logout: token not found or already revoked")


async def revoke_all_for_user(
    db: AsyncSession,
    user_id: int,
    *,
    commit: bool = True,
) -> None:
    """Revoke all refresh tokens for a user (e.g., on password change)."""
    await refresh_crud.revoke_all_for_user(db, user_id, commit=commit)
    if commit:
        logger.info("revoked all refresh tokens for user", extra={"user_id": user_id})
