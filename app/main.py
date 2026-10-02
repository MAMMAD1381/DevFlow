"""Application entrypoint: middleware, error envelope, and router wiring."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.database import dispose_engine
from app.exceptions.base import AppError
from app.middleware import HTTPSRedirectMiddleware, RequestContextMiddleware

configure_logging(settings.log_level)
logger = get_logger("app.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup and shutdown hooks.

    Runs before the app accepts traffic and again after it stops, which is the
    right place for pool warmup and for closing connections cleanly.
    """
    logger.info(
        "startup",
        extra={
            "environment": settings.environment,
            "database": "sqlite" if settings.is_sqlite else "postgres",
        },
    )
    yield
    await dispose_engine()
    logger.info("shutdown", extra={"engine_disposed": True})


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    summary="Exam-focused English learning platform",
    debug=settings.debug,
    lifespan=lifespan,
    # Interactive docs are a dev affordance; production keeps the surface tight.
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

# Middleware runs bottom-up on the way in, so this registration order is the
# reverse of execution order: the request id is set before anything logs.
app.add_middleware(HTTPSRedirectMiddleware)
app.add_middleware(RequestContextMiddleware)
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(api_router, prefix="/api/v1")


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    """Render every expected failure as one consistent envelope.

    The machine-readable ``code`` is what clients branch on; ``message`` is
    for humans. ``request_id`` ties the response back to the server logs.
    """
    request_id = getattr(request.state, "request_id", None)

    logger.warning(
        "app_error",
        extra={
            "error_code": exc.code,
            "status_code": exc.status_code,
            "path": request.url.path,
        },
    )

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.detail,
                "request_id": request_id,
            }
        },
        headers=exc.headers,
    )


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "docs": "/docs",
        "health": "/api/v1/health",
    }
