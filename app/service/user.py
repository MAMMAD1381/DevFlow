from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.user import UserCreate
from app.security.password import hash_password
from app.crud.user import create_user


async def signup(db: AsyncSession, user: UserCreate):
    password_hash = hash_password(user.password)

    return await create_user(
        db,
        username=user.username,
        email=user.email,
        password_hash=password_hash,
    )