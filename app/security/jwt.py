import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt

from app.config import settings

SECRET_KEY = settings.secret_key
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = settings.access_token_expire_minutes
REFRESH_TOKEN_EXPIRE_DAYS = settings.refresh_token_expire_days


def create_access_token(sub: int, expires_delta: timedelta | None = None) -> str:
    expire = datetime.now(UTC) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {"sub": str(sub), "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return int(payload["sub"])
    except jwt.PyJWTError, KeyError, TypeError, ValueError:
        return None


def create_refresh_token() -> str:
    """Generate a cryptographically random opaque refresh token.

    This is NOT a JWT — it's a random URL-safe string. The database
    is the source of truth for validity (hash, expiry, revocation).
    """
    return secrets.token_urlsafe(32)


def hash_refresh_token(raw_token: str) -> str:
    """Hash a raw refresh token for safe storage in the database.

    Uses SHA-256 (not bcrypt/argon2) because refresh tokens are
    high-entropy random strings, not user-chosen passwords.
    """
    return hashlib.sha256(raw_token.encode()).hexdigest()
