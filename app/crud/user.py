from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def create_user(
    db: AsyncSession,
    username: str,
    role: str,
    email: str,
    phone: str | None,
    password_hash: str,
) -> User:
    user = User(
        username=username,
        role=role,
        email=email,
        phone=phone,
        password_hash=password_hash,
    )

    db.add(user)
    await db.commit()
    await db.refresh(user)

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
    username: str | None = None,
    phone: str | None = None,
    password_hash: str | None = None,
) -> User:
    if username is not None:
        user.username = username

    if phone is not None:
        user.phone = phone

    if password_hash is not None:
        user.password_hash = password_hash

    await db.commit()
    await db.refresh(user)

    return user


async def delete_user(
    db: AsyncSession,
    user: User,
) -> None:
    await db.delete(user)
    await db.commit()
