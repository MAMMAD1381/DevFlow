# app/exceptions/handlers.py
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.exceptions.auth import InvalidCredentialsError, DuplicateValueError


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(InvalidCredentialsError)
    async def invalid_credentials_handler(request, exc):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(DuplicateValueError)
    async def user_already_exists_handler(request, exc):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message},
        )