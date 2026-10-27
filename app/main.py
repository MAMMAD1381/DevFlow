import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, log_pool_stats
from app.exceptions.handlers import register_exception_handlers
from app.logging import setup_logging
from app.middleware.body_size import LimitBodySizeMiddleware
from app.middleware.proxy_headers import ProxyHeadersMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_id import RequestIdMiddleware
from app.routes import admin, auth, health, user, word

setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "application starting",
        extra={
            "environment": settings.environment,
            "debug": settings.debug,
            "database_url": settings.database_url,
            "db_pool_size": settings.db_pool_size,
            "db_max_overflow": settings.db_max_overflow,
            "db_pool_timeout": settings.db_pool_timeout,
            "db_pool_recycle": settings.db_pool_recycle,
        },
    )
    log_pool_stats()
    yield
    await engine.dispose()
    logger.info("application shutting down")


app = FastAPI(debug=settings.debug, lifespan=lifespan)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(ProxyHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(LimitBodySizeMiddleware, max_size=settings.max_request_body_size)  # 1 MB
app.add_middleware(
    CORSMiddleware, 
    allow_origins = list(settings.cors_origins.split(',')), 
    allow_credentials=True, 
    allow_methods=["*"], 
    allow_headers=["*"]
)
register_exception_handlers(app)


app.include_router(user.router)
app.include_router(auth.router)
app.include_router(word.router)
app.include_router(health.router)
app.include_router(admin.router)
