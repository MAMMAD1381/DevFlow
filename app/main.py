import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import sanitize_database_url, settings
from app.database import engine, log_pool_stats
from app.exceptions.handlers import register_exception_handlers
from app.logging import setup_logging
from app.metrics import DB_POOL_CHECKEDOUT, DB_POOL_SIZE
from app.middleware import setup_middleware
from app.redis import close_redis, init_redis
from app.routes import include_routers

setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "application starting",
        extra={
            "environment": settings.environment,
            "debug": settings.debug,
            "database_url": sanitize_database_url(settings.database_url),
            "db_pool_size": settings.db_pool_size,
            "db_max_overflow": settings.db_max_overflow,
            "db_pool_timeout": settings.db_pool_timeout,
            "db_pool_recycle": settings.db_pool_recycle,
            "redis_host": settings.redis_host,
            "redis_port": settings.redis_port,
        },
    )
    log_pool_stats()

    await init_redis()

    pool = engine.pool
    DB_POOL_CHECKEDOUT.set(pool.checkedout())
    DB_POOL_SIZE.set(pool.size())

    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            traces_sample_rate=0.1,
            environment=settings.environment,
        )
        logger.info("sentry error monitoring enabled")
    else:
        logger.info("sentry error monitoring disabled (SENTRY_DSN not set)")

    yield

    await close_redis()
    await engine.dispose()
    logger.info("application shutting down")


app = FastAPI(debug=settings.debug, lifespan=lifespan)

setup_middleware(app)
register_exception_handlers(app)
include_routers(app)
