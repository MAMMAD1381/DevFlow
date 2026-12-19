# app/exceptions/handlers.py
import logging
from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.exceptions.auth import (
    DuplicateValueError,
    InvalidCredentialsError,
    NotAuthorizedError,
)
from app.exceptions.common import (
    BadRequestError,
    CooldownError,
    NotFoundError,
    ServiceUnavailableError,
)

logger = logging.getLogger(__name__)


def is_unique_violation(exc: IntegrityError) -> bool:
    """Return True when a SQLAlchemy IntegrityError is PostgreSQL SQLSTATE 23505."""
    orig = getattr(exc, "orig", None)
    for candidate in (orig, getattr(orig, "__cause__", None)):
        if candidate is None:
            continue
        code = getattr(candidate, "sqlstate", None) or getattr(
            candidate, "pgcode", None
        )
        if code == "23505":
            return True
    return False


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(InvalidCredentialsError)
    async def invalid_credentials_handler(request: Request, exc: Exception):
        err = cast(InvalidCredentialsError, exc)
        logger.warning(
            "Auth: Invalid credentials",
            exc_info=(type(err), err, err.__traceback__),
        )

        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.message},
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(DuplicateValueError)
    async def user_already_exists_handler(request: Request, exc: Exception):
        err = cast(DuplicateValueError, exc)
        logger.warning(
            "Auth: User already exists",
            exc_info=(type(err), err, err.__traceback__),
        )

        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.message},
        )

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: Exception):
        err = cast(NotFoundError, exc)
        logger.warning(
            f"Common: {err.message}",
            exc_info=(type(err), err, err.__traceback__),
        )

        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.message},
        )

    @app.exception_handler(BadRequestError)
    async def bad_request_handler(request: Request, exc: Exception):
        err = cast(BadRequestError, exc)
        logger.warning("Common: %s", err.message)
        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.message},
        )

    @app.exception_handler(CooldownError)
    async def cooldown_handler(request: Request, exc: Exception):
        err = cast(CooldownError, exc)
        logger.warning("Common: %s", err.message)
        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.message},
            headers={"Retry-After": str(err.retry_after)},
        )

    @app.exception_handler(ServiceUnavailableError)
    async def service_unavailable_handler(request: Request, exc: Exception):
        err = cast(ServiceUnavailableError, exc)
        logger.error("Common: %s", err.message)
        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.message},
        )

    @app.exception_handler(NotAuthorizedError)
    async def not_authorized_handler(request: Request, exc: Exception):
        err = cast(NotAuthorizedError, exc)
        logger.warning(
            f"Common: {err.message}",
            exc_info=(type(err), err, err.__traceback__),
        )

        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.message},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError):
        if is_unique_violation(exc):
            logger.warning(
                "Database unique constraint violation",
                exc_info=(type(exc), exc, exc.__traceback__),
            )
            return JSONResponse(
                status_code=409,
                content={"detail": "resource already exists"},
            )

        logger.error(
            "Database integrity error",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "internal server error"},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error(
            "Unhandled exception",
            exc_info=(type(exc), exc, exc.__traceback__),
        )

        return JSONResponse(
            status_code=500,
            content={"detail": "internal server error"},
        )
