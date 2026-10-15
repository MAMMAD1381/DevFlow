from sqlalchemy.ext.asyncio import AsyncSession
from app.schemas.user import UserCreate, UserLogin
from app.security.password import hash_password, verify_password
from app.crud.user import create_user, get_user_by_email, get_user_by_phone, get_user_by_username
from app.exceptions.auth import InvalidCredentialsError, IntegrityError


async def signup(db: AsyncSession, user: UserCreate):
    if await get_user_by_email(db, email=user.email):
        raise IntegrityError('User with this email already exists')

    if await get_user_by_username(db, username=user.username):
        raise IntegrityError('User with this username already exists')

    if await get_user_by_phone(db, phone=user.phone):
        raise IntegrityError('User with this phone number already exists')
    
    password_hash = hash_password(user.password)

    return await create_user(
        db,
        username=user.username,
        role="user",
        email=user.email,
        phone=user.phone,
        password_hash=password_hash,
    )

async def login(db: AsyncSession, user: UserLogin):

    existing_user = await get_user_by_email(
        db,
        email=user.email,
    )

    if existing_user is None:
        raise InvalidCredentialsError()

    if not verify_password(user.password, existing_user.password_hash):
        raise InvalidCredentialsError()
    return {'message': f'user{existing_user}'}