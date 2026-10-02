"""Authentication business logic.

This layer owns transaction boundaries: each public function either commits a
complete unit of work or rolls the whole thing back.
"""

from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.crud import user as user_crud
from app.exceptions.auth import (
    InvalidCredentialsError,
    InvalidTokenError,
    RevokedTokenError,
)
from app.exceptions.base import ConflictError
from app.models.user import User
from app.schemas.user import TokenResponse, UserCreate, UserLogin
from app.security import jwt as jwt_utils
from app.security.password import hash_password, verify_and_update, verify_password

# A real Argon2 hash of a random string, used to equalize login timing when
# the email does not exist. Hashing is intentionally slow, so skipping it on
# the miss path would make account enumeration trivial.
DUMMY_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$YWFhZmVoZWFsaGVmYWZm"
    "$8Yq1sZ0Y0k5vE0k1rHqQ0Wj5N3mQ7lXh8C4dP2uT1o"
)


async def signup(db: AsyncSession, payload: UserCreate) -> User:
    """Register a user.

    Raises:
        ConflictError: the email or username is already registered.
    """
    if await user_crud.get_user_by_email(db, payload.email):
        raise ConflictError("A user with that email already exists.")

    if await user_crud.get_user_by_username(db, payload.username):
        raise ConflictError("That username is already taken.")

    new_user = await user_crud.create_user(
        db,
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )

    try:
        await db.commit()
    except IntegrityError:
        # Lost a race with a concurrent signup; the unique index decided.
        await db.rollback()
        raise ConflictError("A user with that email already exists.") from None

    await db.refresh(new_user)
    return new_user


async def login(db: AsyncSession, payload: UserLogin) -> TokenResponse:
    """Verify credentials and issue an access + refresh token pair."""
    user = await user_crud.get_user_by_email(db, payload.email)

    if user is None:
        # Hash anyway so a missing account takes about as long as a wrong
        # password, which would otherwise leak which emails are registered.
        verify_password(payload.password, DUMMY_HASH)
        raise InvalidCredentialsError()

    # verify_and_update reports verification *and* whether the stored hash uses
    # outdated parameters, so a stronger scheme can be rolled out without a
    # mass password reset.
    verified, updated_hash = verify_and_update(payload.password, user.password_hash)
    if not verified:
        raise InvalidCredentialsError()

    if not user.is_active:
        raise InvalidCredentialsError()

    if updated_hash is not None:
        # Opportunistic upgrade while we already hold the plaintext.
        user.password_hash = updated_hash

    return await _issue_token_pair(db, user)


async def refresh_access_token(
    db: AsyncSession,
    refresh_token: str,
) -> TokenResponse:
    """Rotate a refresh token.

    The old token is revoked in the same transaction that stores the new one,
    so a replayed token is detectable.

    Raises:
        InvalidTokenError: unknown, expired, or belonging to a dead account.
        RevokedTokenError: token was already rotated, so every token for that
            user has been revoked as a theft response.
    """
    payload = jwt_utils.decode_refresh_token(refresh_token)
    stored = await user_crud.get_refresh_token_by_jti(db, payload["jti"])

    if stored is None:
        raise InvalidTokenError()

    if stored.is_revoked:
        # Reuse of a rotated token: assume theft and kill the whole family.
        await user_crud.revoke_all_refresh_tokens(db, stored.user_id)
        await db.commit()
        raise RevokedTokenError()

    if stored.is_expired:
        raise InvalidTokenError()

    user = await user_crud.get_user_by_id(db, stored.user_id)
    if user is None or not user.is_active:
        raise InvalidTokenError()

    await user_crud.revoke_refresh_token(db, stored)
    tokens = await _build_tokens(db, user)
    await db.commit()
    return tokens


async def logout(db: AsyncSession, refresh_token: str) -> None:
    """Revoke one refresh token. Logging out twice is not an error."""
    payload = jwt_utils.decode_refresh_token(refresh_token)
    stored = await user_crud.get_refresh_token_by_jti(db, payload["jti"])
    if stored is not None:
        await user_crud.revoke_refresh_token(db, stored)
        await db.commit()


async def logout_everywhere(db: AsyncSession, user: User) -> int:
    """Revoke every active refresh token for this user. Returns the count."""
    revoked = await user_crud.revoke_all_refresh_tokens(db, user.id)
    await db.commit()
    return revoked


async def _issue_token_pair(db: AsyncSession, user: User) -> TokenResponse:
    tokens = await _build_tokens(db, user)
    await db.commit()
    return tokens


async def _build_tokens(db: AsyncSession, user: User) -> TokenResponse:
    """Mint both tokens and record the refresh token's ``jti`` for revocation."""
    access_token = jwt_utils.create_access_token(user.id)
    refresh_token = jwt_utils.create_refresh_token(user.id)

    claims = jwt_utils.decode_refresh_token(refresh_token)
    await user_crud.create_refresh_token(
        db,
        user_id=user.id,
        jti=claims["jti"],
        expires_at=datetime.fromtimestamp(claims["exp"], tz=UTC),
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.access_token_expire_minutes * 60,
        refresh_token=refresh_token,
    )
