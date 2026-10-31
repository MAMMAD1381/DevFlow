import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.staticfiles import StaticFiles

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

# Serve the React frontend (built with Vite) from the same origin
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
DIST_DIR = FRONTEND_DIR / "dist"

if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(DIST_DIR / "assets")), name="assets")

API_PREFIXES = ("auth", "words", "admin", "users", "health", "metrics", "docs", "openapi.json")


@app.get("/{full_path:path}")
async def serve_frontend(full_path: str):
    if full_path.startswith(API_PREFIXES):
        raise HTTPException(status_code=404)
    index_path = DIST_DIR / "index.html" if DIST_DIR.exists() else FRONTEND_DIR / "index.html"
    return FileResponse(str(index_path))
