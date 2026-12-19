import hashlib
import hmac
import json
import secrets
from typing import Any, NoReturn

from app.config import settings
from app.exceptions.common import (
    BadRequestError,
    CooldownError,
    ServiceUnavailableError,
)
from app.redis import ensure_redis


def generate_otp_code() -> str:
    """Return a cryptographically random 6-digit numeric verification code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(purpose: str, subject: str, code: str) -> str:
    """Compute an HMAC-SHA256 digest of an OTP scoped by purpose and subject."""
    msg = f"{purpose}:{subject}:{code}".encode()
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        msg,
        hashlib.sha256,
    ).hexdigest()


def verify_otp_hash(purpose: str, subject: str, code: str, expected_hash: str) -> bool:
    """Compare an OTP code against its stored HMAC digest in constant time."""
    candidate = hash_otp(purpose, subject, code)
    return hmac.compare_digest(candidate, expected_hash)


async def require_redis():
    """Return an active Redis client or fail closed with 503."""
    redis = await ensure_redis()
    if redis is None:
        raise ServiceUnavailableError("verification service temporarily unavailable")
    return redis


async def check_cooldown(purpose: str, subject: str) -> None:
    """Raise CooldownError if an OTP resend cooldown is still active."""
    redis = await require_redis()
    key = f"otp_cooldown:{purpose}:{subject}"
    if await redis.get(key) is not None:
        ttl = await redis.ttl(key)
        retry_after = (
            int(ttl)
            if isinstance(ttl, int) and ttl > 0
            else settings.otp_resend_cooldown_seconds
        )
        raise CooldownError(
            "please wait before requesting another verification code",
            retry_after=retry_after,
        )


async def set_cooldown(purpose: str, subject: str) -> None:
    redis = await require_redis()
    key = f"otp_cooldown:{purpose}:{subject}"
    await redis.set(key, "1", ex=settings.otp_resend_cooldown_seconds)


async def clear_cooldown(purpose: str, subject: str) -> None:
    redis = await require_redis()
    await redis.delete(f"otp_cooldown:{purpose}:{subject}")


async def load_json_state(key: str) -> dict[str, Any] | None:
    redis = await require_redis()
    raw = await redis.get(key)
    if raw is None:
        return None
    data = json.loads(raw)
    return data if isinstance(data, dict) else None


async def save_json_state(key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
    redis = await require_redis()
    await redis.set(key, json.dumps(payload), ex=max(1, ttl_seconds))


async def increment_failed_attempt(
    key: str,
    payload: dict[str, Any],
    *,
    cleanup_keys: tuple[str, ...] = (),
) -> NoReturn:
    """Increment attempts and delete state once otp_max_attempts is reached."""
    redis = await require_redis()
    attempts = int(payload.get("attempts", 0)) + 1
    if attempts >= settings.otp_max_attempts:
        await redis.delete(key, *cleanup_keys)
        raise BadRequestError(
            "too many invalid verification attempts; please request a new code"
        )

    payload["attempts"] = attempts
    ttl = await redis.ttl(key)
    remaining = (
        int(ttl)
        if isinstance(ttl, int) and ttl > 0
        else settings.otp_expire_minutes * 60
    )
    await redis.set(key, json.dumps(payload), ex=max(1, remaining))
    raise BadRequestError("invalid verification code")
