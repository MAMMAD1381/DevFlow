from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import user as user_crud
from app.exceptions.auth import DuplicateValueError, InvalidCredentialsError
from app.models.user import User
from app.schemas import user as user_schema
from app.security.jwt import create_access_token
from app.security.password import hash_password, verify_password


async def signup(db: AsyncSession, user: user_schema.UserCreate):
    if await user_crud.get_user_by_email(db, email=user.email):
        raise DuplicateValueError('User with this email already exists')

    if await user_crud.get_user_by_username(db, username=user.username):
        raise DuplicateValueError('User with this username already exists')

    if user.phone is not None and await user_crud.get_user_by_phone(db, phone=user.phone):
        raise DuplicateValueError("User with this phone number already exists")
    
    password_hash = hash_password(user.password)

    user = await user_crud.create_user(
        db,
        username=user.username,
        role="user",
        email=user.email,
        phone=user.phone,
        password_hash=password_hash,
    )

    token = create_access_token(sub=user.id)

    return {"access_token": token, 'token_type':'bearer', "user": user}


async def login(db: AsyncSession, user: user_schema.UserLogin):

    existing_user = await user_crud.get_user_by_email(
        db,
        email=user.email,
    )

    if existing_user is None or not verify_password(user.password, existing_user.password_hash):
        raise InvalidCredentialsError('wrong email or password')

    token = create_access_token(sub=existing_user.id)

    return {"access_token": token, 'token_type':'bearer', "user": existing_user}

async def update_user(db: AsyncSession, update_info: user_schema.UserUpdate, current_user: User):
    conflict = await user_crud.find_conflicting_user(
        db,
        username=update_info.username,
        phone=update_info.phone,
        exclude_id=current_user.id,
    )
    if conflict:
        raise DuplicateValueError("username or phone already taken")
    
    new_password_hash = None
    if update_info.password is not None:
        new_password_hash = hash_password(update_info.password)

    return await user_crud.update_user(db, current_user, update_info.username, update_info.phone, new_password_hash)


async def delete_user(db: AsyncSession, current_user: User):

    await user_crud.delete_user(db, current_user)
