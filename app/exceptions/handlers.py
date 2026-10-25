# app/exceptions/handlers.py
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.exceptions.auth import (
    DuplicateValueError,
    InvalidCredentialsError,
    NotAuthorizedError,
)
from app.exceptions.common import NotFoundError

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(InvalidCredentialsError)
    async def invalid_credentials_handler(request: Request, exc: Exception):
        logger.warning(
            "Auth: Invalid credentials",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(DuplicateValueError)
    async def user_already_exists_handler(request: Request, exc: Exception):
        logger.warning(
            "Auth: User already exists",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )

    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: Exception):
        logger.warning(
            f"Common: {exc.message}",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )

    @app.exception_handler(NotAuthorizedError)
    async def not_authorized_handler(request: Request, exc: Exception):
        logger.warning(
            f"Common: {exc.message}",
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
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