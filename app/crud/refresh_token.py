from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken


async def create_refresh_token(
    db: AsyncSession,
    *,
    user_id: int,
    token_hash: str,
    family_id: str,
    expires_at: datetime | None = None,
) -> RefreshToken:

    if expires_at is None:
        expires_at = datetime.now(UTC) + timedelta(days=7)
    refresh_token = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        family_id=family_id,
        expires_at=expires_at,
        created_at=datetime.now(UTC),
    )

    db.add(refresh_token)
    await db.commit()
    await db.refresh(refresh_token)

    return refresh_token


async def get_refresh_token_by_hash(
    db: AsyncSession,
    token_hash: str,
    *,
    for_update: bool = False,
) -> RefreshToken | None:
    statement = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    if for_update:
        statement = statement.with_for_update()

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def revoke_refresh_token(
    db: AsyncSession,
    token_id: int,
) -> None:
    statement = (
        update(RefreshToken)
        .where(RefreshToken.id == token_id)
        .values(revoked_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )

    await db.execute(statement)
    await db.commit()


async def revoke_family_refresh_token(
    db: AsyncSession,
    family_id: str,
) -> None:
    statement = (
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id)
        .values(revoked_at=datetime.now(UTC))
    )

    await db.execute(statement, execution_options={"synchronize_session": False})
    await db.commit()


async def delete_expired_refresh_tokens(
    db: AsyncSession,
) -> int:
    statement = (
        delete(RefreshToken)
        .where(RefreshToken.expires_at <= datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )

    result = cast(CursorResult[Any], await db.execute(statement))
    await db.commit()

    return int(result.rowcount or 0)


async def revoke_all_for_user(
    db: AsyncSession,
    user_id: int,
    *,
    commit: bool = True,
) -> None:
    statement = (
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id)
        .where(RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )
    await db.execute(statement)
    if commit:
        await db.commit()


async def rotate_refresh_token(
    db: AsyncSession,
    old_token: RefreshToken,
    new_token_hash: str,
    family_id: str,
    expires_at: datetime | None = None,
) -> RefreshToken | None:
    now = datetime.now(UTC)
    if expires_at is None:
        expires_at = now + timedelta(days=7)

    # 1. Create new token first
    new_token = RefreshToken(
        user_id=old_token.user_id,
        token_hash=new_token_hash,
        family_id=family_id,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(new_token)
    await db.flush()  # get new_token.id

    # 2. Revoke old + link to new only if not already revoked
    result = cast(
        CursorResult[Any],
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.id == old_token.id)
            .where(RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now, replaced_by_id=new_token.id)
            .execution_options(synchronize_session=False)
        ),
    )
    if result.rowcount != 1:
        await db.rollback()
        return None

    await db.commit()
    await db.refresh(new_token)
    return new_token
