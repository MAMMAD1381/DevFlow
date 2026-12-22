import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.crud import user as user_crud
from app.exceptions.auth import (
    DuplicateValueError,
    InvalidCredentialsError,
    NotAuthorizedError,
)
from app.exceptions.common import (
    BadRequestError,
    CooldownError,
    ServiceUnavailableError,
)
from app.exceptions.handlers import is_unique_violation
from app.middleware.rate_limit import check_sliding_window_limit
from app.models.user import User
from app.redis import ensure_redis
from app.schemas import user as user_schema
from app.security.password import hash_password_async, verify_password_async
from app.service import auth as auth_service
from app.service import otp as otp_service
from app.service.job import (
    enqueue_email_change_verification_email,
    enqueue_login_email,
    enqueue_password_reset_email,
    enqueue_phone_verification_otp,
    enqueue_signup_verification_email,
    enqueue_welcome_email,
)

logger = logging.getLogger(__name__)


def _pending_signup_key(email_key: str) -> str:
    return f"pending_signup:{email_key}"


def _pending_username_key(username: str) -> str:
    return f"pending_signup_username:{username}"


def _pending_phone_key(phone: str) -> str:
    return f"pending_signup_phone:{phone}"


def _phone_verify_key(user_id: int) -> str:
    return f"phone_verify:{user_id}"


def _password_reset_key(email_key: str) -> str:
    return f"password_reset:{email_key}"


async def signup(db: AsyncSession, user: user_schema.UserCreate) -> dict:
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

    email_key = user.email.lower()
    redis = await otp_service.require_redis()

    reserved_user_owner = await redis.get(_pending_username_key(user.username))
    if reserved_user_owner is not None and reserved_user_owner != email_key:
        raise DuplicateValueError("User with this username already exists")

    if user.phone is not None:
        reserved_phone_owner = await redis.get(_pending_phone_key(user.phone))
        if reserved_phone_owner is not None and reserved_phone_owner != email_key:
            raise DuplicateValueError("User with this phone number already exists")

    await otp_service.check_cooldown("signup", email_key)

    # Release checked-out DB connection and close read transaction before Argon2 offload.
    await db.rollback()
    password_hash = await hash_password_async(user.password)

    existing_pending = await otp_service.load_json_state(_pending_signup_key(email_key))
    if existing_pending is not None:
        old_username = existing_pending.get("username")
        old_phone = existing_pending.get("phone")
        if old_username and old_username != user.username:
            await redis.delete(_pending_username_key(str(old_username)))
        if old_phone and old_phone != user.phone:
            await redis.delete(_pending_phone_key(str(old_phone)))

    expire_seconds = settings.otp_expire_minutes * 60
    code = otp_service.generate_otp_code()
    pending_payload = {
        "email": user.email,
        "username": user.username,
        "phone": user.phone,
        "password_hash": password_hash,
        "otp_hash": otp_service.hash_otp("signup", email_key, code),
        "attempts": 0,
    }
    await otp_service.save_json_state(
        _pending_signup_key(email_key), pending_payload, expire_seconds
    )
    await redis.set(_pending_username_key(user.username), email_key, ex=expire_seconds)
    if user.phone is not None:
        await redis.set(_pending_phone_key(user.phone), email_key, ex=expire_seconds)
    await otp_service.set_cooldown("signup", email_key)

    await enqueue_signup_verification_email(
        db,
        email=user.email,
        username=user.username,
        code=code,
        expire_minutes=settings.otp_expire_minutes,
    )

    logger.info(
        "signup verification code sent",
        extra={"email": user.email, "username": user.username},
    )

    return {
        "message": "Verification code sent to your email",
        "email": user.email,
        "expires_in": expire_seconds,
        "resend_after": settings.otp_resend_cooldown_seconds,
    }


async def verify_signup(
    db: AsyncSession, payload: user_schema.SignupVerifyRequest
) -> dict:
    email_key = payload.email.lower()
    pending_key = _pending_signup_key(email_key)
    pending = await otp_service.load_json_state(pending_key)
    if pending is None:
        raise BadRequestError("verification code expired or no pending signup found")

    cleanup_keys: list[str] = [_pending_username_key(str(pending["username"]))]
    if pending.get("phone"):
        cleanup_keys.append(_pending_phone_key(str(pending["phone"])))

    if not otp_service.verify_otp_hash(
        "signup", email_key, payload.code, str(pending["otp_hash"])
    ):
        await otp_service.increment_failed_attempt(
            pending_key, pending, cleanup_keys=tuple(cleanup_keys)
        )

    redis = await otp_service.require_redis()
    try:
        created_user = await user_crud.create_user(
            db,
            username=str(pending["username"]),
            role="user",
            email=str(pending["email"]),
            phone=pending.get("phone"),
            password_hash=str(pending["password_hash"]),
            email_verified=True,
        )
    except IntegrityError as exc:
        await db.rollback()
        await redis.delete(pending_key, *cleanup_keys)
        if is_unique_violation(exc):
            logger.warning(
                "signup verification raced on unique user constraint",
                extra={"email": pending["email"], "username": pending["username"]},
            )
            raise DuplicateValueError(
                "User with this email, username, or phone already exists"
            ) from exc
        raise

    await redis.delete(pending_key, *cleanup_keys)
    await otp_service.clear_cooldown("signup", email_key)

    logger.info(
        "user signed up and verified email",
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


async def resend_signup_otp(
    db: AsyncSession, payload: user_schema.SignupResendRequest
) -> dict:
    email_key = payload.email.lower()
    pending_key = _pending_signup_key(email_key)
    pending = await otp_service.load_json_state(pending_key)
    if pending is None:
        raise BadRequestError("verification code expired or no pending signup found")

    await otp_service.check_cooldown("signup", email_key)

    redis = await otp_service.require_redis()
    expire_seconds = settings.otp_expire_minutes * 60
    code = otp_service.generate_otp_code()
    pending["otp_hash"] = otp_service.hash_otp("signup", email_key, code)
    pending["attempts"] = 0

    await otp_service.save_json_state(pending_key, pending, expire_seconds)
    await redis.set(
        _pending_username_key(str(pending["username"])), email_key, ex=expire_seconds
    )
    if pending.get("phone"):
        await redis.set(
            _pending_phone_key(str(pending["phone"])), email_key, ex=expire_seconds
        )
    await otp_service.set_cooldown("signup", email_key)

    await enqueue_signup_verification_email(
        db,
        email=str(pending["email"]),
        username=str(pending["username"]),
        code=code,
        expire_minutes=settings.otp_expire_minutes,
    )

    return {
        "message": "Verification code resent to your email",
        "email": str(pending["email"]),
        "expires_in": expire_seconds,
        "resend_after": settings.otp_resend_cooldown_seconds,
    }


async def request_email_change(
    db: AsyncSession,
    current_user: User,
    payload: user_schema.EmailChangeSendOtpRequest,
) -> dict:
    if payload.new_email.lower() == current_user.email.lower():
        raise BadRequestError("new email must be different from current email")

    if await user_crud.get_user_by_email(db, email=payload.new_email):
        raise DuplicateValueError("User with this email already exists")

    subject_id = str(current_user.id)
    await otp_service.check_cooldown("email_change", subject_id)

    expire_seconds = settings.otp_expire_minutes * 60
    code = otp_service.generate_otp_code()
    otp_subject = f"{current_user.id}:{payload.new_email.lower()}"
    state = {
        "new_email": payload.new_email,
        "otp_hash": otp_service.hash_otp("email_change", otp_subject, code),
        "attempts": 0,
    }
    await otp_service.save_json_state(
        f"email_change:{current_user.id}", state, expire_seconds
    )
    await otp_service.set_cooldown("email_change", subject_id)

    await enqueue_email_change_verification_email(
        db,
        user_id=current_user.id,
        email=payload.new_email,
        username=current_user.username,
        code=code,
        expire_minutes=settings.otp_expire_minutes,
    )

    return {
        "message": "Verification code sent to your new email address",
        "expires_in": expire_seconds,
        "resend_after": settings.otp_resend_cooldown_seconds,
    }


async def verify_email_change(
    db: AsyncSession,
    current_user: User,
    payload: user_schema.EmailChangeVerifyRequest,
) -> User:
    state_key = f"email_change:{current_user.id}"
    state = await otp_service.load_json_state(state_key)
    if state is None:
        raise BadRequestError("verification code expired or not found")

    new_email = str(state["new_email"])
    otp_subject = f"{current_user.id}:{new_email.lower()}"
    if not otp_service.verify_otp_hash(
        "email_change", otp_subject, payload.code, str(state["otp_hash"])
    ):
        await otp_service.increment_failed_attempt(state_key, state)

    redis = await otp_service.require_redis()
    existing = await user_crud.get_user_by_email(db, email=new_email)
    if existing is not None and existing.id != current_user.id:
        await redis.delete(state_key)
        raise DuplicateValueError("User with this email already exists")

    try:
        updated_user = await user_crud.update_user(
            db,
            current_user,
            {"email": new_email, "email_verified": True},
        )
    except IntegrityError as exc:
        await db.rollback()
        await redis.delete(state_key)
        if is_unique_violation(exc):
            raise DuplicateValueError("User with this email already exists") from exc
        raise

    await redis.delete(state_key)
    await otp_service.clear_cooldown("email_change", str(current_user.id))
    logger.info(
        "user verified and updated email",
        extra={"user_id": updated_user.id, "email": updated_user.email},
    )
    return updated_user


async def request_phone_verification(
    db: AsyncSession,
    current_user: User,
    payload: user_schema.PhoneSendOtpRequest | None = None,
) -> dict:
    target_phone = (
        payload.phone
        if (payload is not None and payload.phone is not None)
        else current_user.phone
    )
    if target_phone is None:
        raise BadRequestError("phone number is required")

    if target_phone == current_user.phone and current_user.phone_verified:
        raise BadRequestError("phone number is already verified")

    existing = await user_crud.get_user_by_phone(db, phone=target_phone)
    if existing is not None and existing.id != current_user.id:
        raise DuplicateValueError("User with this phone number already exists")

    await otp_service.require_redis()
    user_subject = str(current_user.id)
    await otp_service.check_cooldown("phone", user_subject)
    await otp_service.check_cooldown("phone_number", target_phone)

    if settings.rate_limit_enabled:
        user_allowed, user_retry = await check_sliding_window_limit(
            f"rl:sms:user:{current_user.id}",
            limit=settings.sms_rate_limit_per_user,
            window=settings.sms_rate_limit_window,
        )
        if user_allowed is None:
            raise ServiceUnavailableError("rate limiter unavailable")
        if not user_allowed:
            raise CooldownError(
                "too many SMS verification requests for this user",
                retry_after=user_retry,
            )

        phone_allowed, phone_retry = await check_sliding_window_limit(
            f"rl:sms:phone:{target_phone}",
            limit=settings.sms_rate_limit_per_phone,
            window=settings.sms_rate_limit_window,
        )
        if phone_allowed is None:
            raise ServiceUnavailableError("rate limiter unavailable")
        if not phone_allowed:
            raise CooldownError(
                "too many SMS verification requests for this phone number",
                retry_after=phone_retry,
            )

    expire_seconds = settings.otp_expire_minutes * 60
    code = otp_service.generate_otp_code()
    otp_subject = f"{current_user.id}:{target_phone}"
    state = {
        "phone": target_phone,
        "otp_hash": otp_service.hash_otp("phone", otp_subject, code),
        "attempts": 0,
    }
    await otp_service.save_json_state(
        _phone_verify_key(current_user.id), state, expire_seconds
    )
    await otp_service.set_cooldown("phone", user_subject)
    await otp_service.set_cooldown("phone_number", target_phone)

    await enqueue_phone_verification_otp(
        db,
        user_id=current_user.id,
        email=current_user.email,
        username=current_user.username,
        phone=target_phone,
        code=code,
        expire_minutes=settings.otp_expire_minutes,
    )

    logger.info(
        "phone verification code sent",
        extra={"user_id": current_user.id, "phone": target_phone},
    )
    return {
        "message": "Verification code sent for your phone number",
        "expires_in": expire_seconds,
        "resend_after": settings.otp_resend_cooldown_seconds,
    }


async def verify_phone(
    db: AsyncSession,
    current_user: User,
    payload: user_schema.PhoneVerifyRequest,
) -> User:
    state_key = _phone_verify_key(current_user.id)
    state = await otp_service.load_json_state(state_key)
    if state is None:
        raise BadRequestError("verification code expired or not found")

    target_phone = str(state["phone"])
    otp_subject = f"{current_user.id}:{target_phone}"
    if not otp_service.verify_otp_hash(
        "phone", otp_subject, payload.code, str(state["otp_hash"])
    ):
        await otp_service.increment_failed_attempt(state_key, state)

    redis = await otp_service.require_redis()
    existing = await user_crud.get_user_by_phone(db, phone=target_phone)
    if existing is not None and existing.id != current_user.id:
        await redis.delete(state_key)
        raise DuplicateValueError("User with this phone number already exists")

    try:
        updated_user = await user_crud.update_user(
            db,
            current_user,
            {"phone": target_phone, "phone_verified": True},
        )
    except IntegrityError as exc:
        await db.rollback()
        await redis.delete(state_key)
        if is_unique_violation(exc):
            raise DuplicateValueError(
                "User with this phone number already exists"
            ) from exc
        raise

    await redis.delete(state_key)
    await otp_service.clear_cooldown("phone", str(current_user.id))
    await otp_service.clear_cooldown("phone_number", target_phone)
    logger.info(
        "user verified phone number",
        extra={"user_id": updated_user.id, "phone": updated_user.phone},
    )
    return updated_user


async def request_password_reset(
    db: AsyncSession,
    payload: user_schema.PasswordForgotRequest,
) -> dict:
    expire_seconds = settings.otp_expire_minutes * 60
    generic_response = {
        "message": (
            "If an account exists for that email, a password reset code has been sent"
        ),
        "expires_in": expire_seconds,
        "resend_after": settings.otp_resend_cooldown_seconds,
    }

    redis = await otp_service.require_redis()
    email_key = payload.email.lower()
    existing_user = await user_crud.get_user_by_email_ci(db, email=payload.email)
    if existing_user is None or not existing_user.email_verified:
        logger.info("password reset requested for unknown or unverified email")
        return generic_response

    # Enforce cooldown silently to avoid leaking account existence via 429 vs 200.
    cooldown_key = f"otp_cooldown:password_reset:{email_key}"
    if await redis.get(cooldown_key) is not None:
        logger.info(
            "password reset request suppressed by cooldown",
            extra={"user_id": existing_user.id},
        )
        return generic_response

    code = otp_service.generate_otp_code()
    state = {
        "user_id": existing_user.id,
        "otp_hash": otp_service.hash_otp("password_reset", email_key, code),
        "attempts": 0,
    }
    await otp_service.save_json_state(
        _password_reset_key(email_key), state, expire_seconds
    )
    await otp_service.set_cooldown("password_reset", email_key)

    await enqueue_password_reset_email(
        db,
        user_id=existing_user.id,
        email=existing_user.email,
        username=existing_user.username,
        code=code,
        expire_minutes=settings.otp_expire_minutes,
    )
    logger.info(
        "password reset code sent",
        extra={"user_id": existing_user.id},
    )
    return generic_response


async def reset_password(
    db: AsyncSession,
    payload: user_schema.PasswordResetRequest,
) -> int:
    email_key = payload.email.lower()
    state_key = _password_reset_key(email_key)
    state = await otp_service.load_json_state(state_key)
    if state is None:
        raise BadRequestError("invalid or expired password reset code")

    if not otp_service.verify_otp_hash(
        "password_reset", email_key, payload.code, str(state["otp_hash"])
    ):
        await otp_service.increment_failed_attempt(state_key, state)

    redis = await otp_service.require_redis()
    user_id = int(state["user_id"])

    # Release checked-out DB connection and close read transaction before Argon2 offload.
    await db.rollback()
    password_hash = await hash_password_async(payload.new_password)

    target_user = await user_crud.get_user_by_id(db, user_id=user_id)
    if target_user is None or target_user.email.lower() != email_key:
        await redis.delete(state_key)
        raise BadRequestError("invalid or expired password reset code")

    try:
        await user_crud.update_user(
            db,
            target_user,
            {"password_hash": password_hash},
            commit=False,
        )
        await auth_service.revoke_all_for_user(db, user_id, commit=False)
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    await redis.delete(state_key)
    await otp_service.clear_cooldown("password_reset", email_key)
    logger.info(
        "user reset password and revoked all refresh tokens",
        extra={"user_id": user_id},
    )
    return user_id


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

    if not verified_user.email_verified:
        logger.warning(
            "unverified user attempted login",
            extra={"user_id": verified_user.id, "email": user.email},
        )
        raise NotAuthorizedError("email address is not verified")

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

    updates: dict[str, str | bool | None] = {}
    if "username" in update_info.model_fields_set:
        updates["username"] = update_info.username
    phone_changed = (
        "phone" in update_info.model_fields_set
        and update_info.phone != current_user.phone
    )
    if "phone" in update_info.model_fields_set:
        updates["phone"] = update_info.phone
    if phone_changed:
        updates["phone_verified"] = False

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

    if phone_changed:
        redis = await ensure_redis()
        if redis is not None:
            await redis.delete(_phone_verify_key(user_id))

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
