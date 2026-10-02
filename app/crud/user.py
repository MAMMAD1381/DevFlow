"""Data access for users and refresh tokens.

CRUD functions flush but never commit. Transaction boundaries belong to the
service layer, otherwise a multi-step operation can half-apply on failure.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import RefreshToken, User, utc_now

# --- users ---------------------------------------------------------------


async def create_user(
    db: AsyncSession,
    *,
    username: str,
    email: str,
    password_hash: str,
) -> User:
    user = User(
        username=username,
        email=email,
        password_hash=password_hash,
    )
    db.add(user)
    # Flush, not commit: the row gets an id, but the transaction stays open.
    await db.flush()
    return user


async def get_user_by_id(db: AsyncSession, user_id: int) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_user_by_username(db: AsyncSession, username: str) -> User | None:
    result = await db.execute(select(User).where(User.username == username))
    return result.scalar_one_or_none()


async def get_users(
    db: AsyncSession,
    *,
    skip: int = 0,
    limit: int = 100,
) -> list[User]:
    statement = select(User).offset(skip).limit(limit).order_by(User.id)
    result = await db.execute(statement)
    return list(result.scalars().all())


async def count_users(db: AsyncSession) -> int:
    from sqlalchemy import func

    result = await db.execute(select(func.count()).select_from(User))
    return int(result.scalar_one())


async def update_user(
    db: AsyncSession,
    user: User,
    *,
    username: str | None = None,
    email: str | None = None,
    password_hash: str | None = None,
) -> User:
    if username is not None:
        user.username = username
    if email is not None:
        user.email = email
    if password_hash is not None:
        user.password_hash = password_hash

    user.updated_at = utc_now()
    await db.flush()
    return user


async def delete_user(db: AsyncSession, user: User) -> None:
    await db.delete(user)
    await db.flush()


# --- refresh tokens ------------------------------------------------------


async def create_refresh_token(
    db: AsyncSession,
    *,
    user_id: int,
    jti: str,
    expires_at: datetime,
) -> RefreshToken:
    token = RefreshToken(user_id=user_id, jti=jti, expires_at=expires_at)
    db.add(token)
    await db.flush()
    return token


async def get_refresh_token_by_jti(db: AsyncSession, jti: str) -> RefreshToken | None:
    result = await db.execute(select(RefreshToken).where(RefreshToken.jti == jti))
    return result.scalar_one_or_none()


async def revoke_refresh_token(
    db: AsyncSession,
    token: RefreshToken,
    *,
    revoked_at: datetime | None = None,
) -> RefreshToken:
    """Idempotent: revoking an already-revoked token keeps the first timestamp."""
    if token.revoked_at is None:
        token.revoked_at = revoked_at or utc_now()
        await db.flush()
    return token


async def revoke_all_refresh_tokens(db: AsyncSession, user_id: int) -> int:
    """Logout-everywhere. Returns how many rows were revoked."""
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
    )
    tokens = list(result.scalars().all())
    now = utc_now()
    for token in tokens:
        token.revoked_at = now
    await db.flush()
    return len(tokens)
