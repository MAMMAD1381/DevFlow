"""Application exceptions."""

from app.exceptions.auth import (
    ExpiredTokenError,
    InactiveUserError,
    InvalidCredentialsError,
    InvalidTokenError,
    RevokedTokenError,
)
from app.exceptions.base import (
    AppError,
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ValidationError,
)

__all__ = [
    "AppError",
    "AuthenticationError",
    "ConflictError",
    "ExpiredTokenError",
    "InactiveUserError",
    "InvalidCredentialsError",
    "InvalidTokenError",
    "NotFoundError",
    "PermissionDeniedError",
    "RateLimitError",
    "RevokedTokenError",
    "ValidationError",
]
