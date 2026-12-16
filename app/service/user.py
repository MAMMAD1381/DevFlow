import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import user as user_crud
from app.exceptions.auth import DuplicateValueError, InvalidCredentialsError
from app.exceptions.handlers import is_unique_violation
from app.models.user import User
from app.schemas import user as user_schema
from app.security.password import hash_password_async, verify_password_async
from app.service import auth as auth_service
from app.service.job import enqueue_login_email, enqueue_welcome_email

logger = logging.getLogger(__name__)


async def signup(db: AsyncSession, user: user_schema.UserCreate):
    if await user_crud.get_user_by_email(db, email=user.email):
        logger.warning(
            "user tried to signup with email that already exists",
            extra={"user_id": None, "email": user.email},
        )
        raise DuplicateValueError("User with this email already exists")

    if await user_crud.get_user_by_username(db, username=user.username):
        logger.warning(
            "user tried to signup with username that already exists",
            extra={"user_id": None, "username": user.username},
        )
        raise DuplicateValueError("User with this username already exists")

    if user.phone is not None and await user_crud.get_user_by_phone(
        db, phone=user.phone
    ):
        logger.warning(
            "user tried to signup with phone number that already exists",
            extra={"user_id": None, "phone": user.phone},
        )
        raise DuplicateValueError("User with this phone number already exists")

    # Release checked-out DB connection and close read transaction before Argon2 offload.
    await db.rollback()
    password_hash = await hash_password_async(user.password)

    try:
        created_user = await user_crud.create_user(
            db,
            username=user.username,
            role="user",
            email=user.email,
            phone=user.phone,
            password_hash=password_hash,
        )
    except IntegrityError as exc:
        await db.rollback()
        if is_unique_violation(exc):
            logger.warning(
                "signup raced on unique user constraint",
                extra={"email": user.email, "username": user.username},
            )
            raise DuplicateValueError(
                "User with this email, username, or phone already exists"
            ) from exc
        raise

    logger.info(
        "user signed up",
        extra={
            "user_id": created_user.id,
            "role": created_user.role,
            "email": created_user.email,
            "username": created_user.username,
            "phone": created_user.phone,
        },
    )

    await enqueue_welcome_email(
        db,
        user_id=created_user.id,
        email=created_user.email,
        username=created_user.username,
    )

    return await auth_service.issue_tokens(db, created_user)


async def login(db: AsyncSession, user: user_schema.UserLogin):
    existing_user = await user_crud.get_user_by_email(
        db,
        email=user.email,
    )
    user_id = existing_user.id if existing_user is not None else None
    stored_hash = existing_user.password_hash if existing_user is not None else None
    # Release checked-out DB connection and close read transaction before Argon2 offload.
    await db.rollback()

    if (
        user_id is None
        or stored_hash is None
        or not await verify_password_async(user.password, stored_hash)
    ):
        logger.warning(
            "user tried to login with wrong email or password",
            extra={"user_id": None, "email": user.email},
        )
        raise InvalidCredentialsError("wrong email or password")

    verified_user = await user_crud.get_user_by_id(db, user_id=user_id)
    if verified_user is None:
        logger.warning(
            "user no longer exists after password verification",
            extra={"user_id": user_id, "email": user.email},
        )
        raise InvalidCredentialsError("wrong email or password")

    logger.info(
        "user logged in", extra={"user_id": verified_user.id, "email": user.email}
    )

    await enqueue_login_email(
        db,
        user_id=verified_user.id,
        email=verified_user.email,
        username=verified_user.username,
    )

    return await auth_service.issue_tokens(db, verified_user)


async def update_user(
    db: AsyncSession, update_info: user_schema.UserUpdate, current_user: User
):
    user_id = current_user.id
    conflict = await user_crud.find_conflicting_user(
        db,
        username=update_info.username,
        phone=update_info.phone,
        exclude_id=user_id,
    )
    if conflict:
        logger.warning(
            "user tried to update username or phone that already taken",
            extra={
                "user_id": user_id,
                "username": update_info.username,
                "phone": update_info.phone,
            },
        )
        raise DuplicateValueError("username or phone already taken")

    updates: dict[str, str | None] = {}
    if "username" in update_info.model_fields_set:
        updates["username"] = update_info.username
    if "phone" in update_info.model_fields_set:
        updates["phone"] = update_info.phone

    target_user = current_user
    if update_info.password is not None:
        # Release checked-out DB connection and close read transaction before Argon2 offload.
        await db.rollback()
        updates["password_hash"] = await hash_password_async(update_info.password)
        reloaded_user = await user_crud.get_user_by_id(db, user_id=user_id)
        if reloaded_user is None:
            raise InvalidCredentialsError("validating credentials failed")
        target_user = reloaded_user

    try:
        new_user = await user_crud.update_user(db, target_user, updates, commit=False)
        if update_info.password is not None:
            await auth_service.revoke_all_for_user(db, user_id, commit=False)
        await db.commit()
        await db.refresh(new_user)
    except IntegrityError as exc:
        await db.rollback()
        if is_unique_violation(exc):
            logger.warning(
                "user update raced on unique constraint",
                extra={"user_id": user_id},
            )
            raise DuplicateValueError("username or phone already taken") from exc
        raise
    except Exception:
        await db.rollback()
        raise

    if update_info.password is not None:
        logger.info(
            "revoked all refresh tokens after password change",
            extra={"user_id": user_id},
        )

    logger.info(
        "user updated",
        extra={
            "user_id": new_user.id,
            "username": update_info.username,
            "phone": update_info.phone,
        },
    )

    return new_user


async def delete_user(db: AsyncSession, current_user: User):
    await user_crud.delete_user(db, current_user)
    logger.info("user deleted", extra={"user_id": current_user.id})
