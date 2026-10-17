from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User
from app.schemas.user import UserCreate, UserLogin, UserUpdate
from app.security.jwt import create_access_token
from app.security.password import hash_password, verify_password
from app.crud.user import create_user, find_conflicting_user, get_user_by_email, get_user_by_phone, get_user_by_username, update_user as update_user_crud
from app.exceptions.auth import InvalidCredentialsError, IntegrityError


async def signup(db: AsyncSession, user: UserCreate):
    if await get_user_by_email(db, email=user.email):
        raise IntegrityError('User with this email already exists')

    if await get_user_by_username(db, username=user.username):
        raise IntegrityError('User with this username already exists')

    if user.phone is not None and await get_user_by_phone(db, phone=user.phone):
        raise IntegrityError("User with this phone number already exists")
    
    password_hash = hash_password(user.password)

    user = await create_user(
        db,
        username=user.username,
        role="user",
        email=user.email,
        phone=user.phone,
        password_hash=password_hash,
    )

    token = create_access_token(sub=user.id)

    return {"access_token": token, 'token_type':'bearer', "user": user}


async def login(db: AsyncSession, user: UserLogin):

    existing_user = await get_user_by_email(
        db,
        email=user.email,
    )

    if existing_user is None or not verify_password(user.password, existing_user.password_hash):
        raise InvalidCredentialsError('wrong email or password')

    token = create_access_token(sub=existing_user.id)

    return {"access_token": token, 'token_type':'bearer', "user": existing_user}

async def update_user(db: AsyncSession, update_info: UserUpdate, current_user: User):
    conflict = await find_conflicting_user(
        db,
        username=update_info.username,
        phone=update_info.phone,
        exclude_id=current_user.id,
    )
    if conflict:
        raise IntegrityError("username or phone already taken")

    if update_info.password is not None:
        new_password_hash = hash_password(update_info.password)

    return await update_user_crud(db, current_user, update_info.username, update_info.phone, new_password_hash)
