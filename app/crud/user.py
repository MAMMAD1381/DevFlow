from collections.abc import Mapping

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def create_user(
    db: AsyncSession,
    username: str,
    role: str,
    email: str,
    phone: str | None,
    password_hash: str | None,
    *,
    email_verified: bool = False,
    phone_verified: bool = False,
    commit: bool = True,
) -> User:
    user = User(
        username=username,
        role=role,
        email=email,
        email_verified=email_verified,
        phone=phone,
        phone_verified=phone_verified,
        password_hash=password_hash,
    )

    db.add(user)
    if commit:
        await db.commit()
        await db.refresh(user)
    else:
        await db.flush()

    return user


async def get_user_by_id(
    db: AsyncSession,
    user_id: int,
) -> User | None:
    statement = select(User).where(User.id == user_id)

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def get_user_by_username(
    db: AsyncSession,
    username: str,
) -> User | None:
    statement = select(User).where(User.username == username)

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def get_user_by_email(
    db: AsyncSession,
    email: str,
) -> User | None:
    statement = select(User).where(User.email == email)

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def get_user_by_email_ci(
    db: AsyncSession,
    email: str,
) -> User | None:
    statement = select(User).where(func.lower(User.email) == email.lower())

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def get_user_by_phone(
    db: AsyncSession,
    phone: str,
) -> User | None:
    statement = select(User).where(User.phone == phone)

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def get_users(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 100,
) -> list[User]:
    statement = select(User).offset(skip).limit(limit)

    result = await db.execute(statement)

    return list(result.scalars().all())


async def find_conflicting_user(
    db: AsyncSession, *, username: str | None, phone: str | None, exclude_id: int
) -> User | None:
    conditions = []
    if username is not None:
        conditions.append(User.username == username)
    if phone is not None:
        conditions.append(User.phone == phone)
    if not conditions:
        return None
    result = await db.execute(
        select(User).where(or_(*conditions)).where(User.id != exclude_id)
    )
    return result.scalar_one_or_none()


async def update_user(
    db: AsyncSession,
    user: User,
    updates: Mapping[str, str | bool | None],
    *,
    commit: bool = True,
) -> User:
    for field_name, value in updates.items():
        setattr(user, field_name, value)

    if commit:
        await db.commit()
        await db.refresh(user)
    else:
        await db.flush()

    return user


async def delete_user(
    db: AsyncSession,
    user: User,
) -> None:
    await db.delete(user)
    await db.commit()
