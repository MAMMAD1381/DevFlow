"""Domain exceptions.

Every exception carries the HTTP status and a stable machine-readable code, so
:mod:`app.main` can render one consistent error envelope without a handler per
exception type.
"""

from typing import Any


class AppError(Exception):
    """Base class for expected, user-facing failures."""

    status_code: int = 500
    code: str = "internal_error"
    detail: str = "An unexpected error occurred."

    def __init__(
        self,
        detail: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        headers: dict[str, str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        if detail is not None:
            self.detail = detail
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.headers = headers
        self.extra = extra or {}
        super().__init__(self.detail)


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    detail = "The requested resource was not found."


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    detail = "The resource already exists."


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"
    detail = "The submitted data is invalid."


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_error"
    detail = "Could not validate credentials."


class PermissionDeniedError(AppError):
    status_code = 403
    code = "permission_denied"
    detail = "You do not have permission to perform this action."


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"
    detail = "Too many requests."

    def __init__(self, retry_after: int = 60, **kwargs: Any) -> None:
        headers = {"Retry-After": str(retry_after)}
        super().__init__(headers=headers, **kwargs)
