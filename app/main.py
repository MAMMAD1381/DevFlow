import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from sqlalchemy.pool import QueuePool

from app.cli import create_admin
from app.config import find_secret_issues, sanitize_database_url, settings
from app.database import SessionLocal, engine, log_pool_stats
from app.exceptions.handlers import register_exception_handlers
from app.logging_config import setup_logging
from app.metrics import DB_POOL_CHECKEDOUT, DB_POOL_SIZE
from app.middleware import setup_middleware
from app.rabbitmq import RabbitMQ
from app.redis import close_redis, init_redis
from app.routes import include_routers
from app.tracing import setup_tracing
from app.websockets.consumer import consume_job_completed
from app.websockets.manager import ConnectionManager

setup_logging()

logger = logging.getLogger(__name__)


async def _seed_initial_admin() -> None:
    """Seed the bootstrap admin user if credentials are configured."""
    admin_email = settings.seeder_admin_email
    admin_username = settings.seeder_admin_username
    admin_password = settings.seeder_admin_password
    if not admin_email or not admin_username or not admin_password:
        logger.info(
            "admin seeder skipped: SEEDER_ADMIN_EMAIL/USERNAME/PASSWORD not set"
        )
        return

    async with SessionLocal() as db:
        await create_admin(
            db,
            email=admin_email,
            username=admin_username,
            password=admin_password,
        )


def _init_sentry() -> None:
    """Initialize Sentry error monitoring when SENTRY_DSN is configured."""
    if not settings.sentry_dsn:
        logger.info("sentry error monitoring disabled (SENTRY_DSN not set)")
        return

    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        traces_sample_rate=0.1,
        environment=settings.environment,
    )
    logger.info("sentry error monitoring enabled")


@asynccontextmanager
async def lifespan(app: FastAPI):
    secret_issues = find_secret_issues(settings)
    if secret_issues:
        if settings.environment == "production":
            raise RuntimeError(
                "Refusing to start in production with invalid secrets: "
                + "; ".join(secret_issues)
            )
        logger.warning(
            "weak or placeholder secrets configured in non-production environment",
            extra={"issues": secret_issues},
        )
    manager = ConnectionManager()
    app.state.manager = manager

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
    await RabbitMQ.init()
    await _seed_initial_admin()

    app.state.job_completed_task = asyncio.create_task(consume_job_completed(manager))

    pool = engine.pool
    if isinstance(pool, QueuePool):
        DB_POOL_CHECKEDOUT.set(pool.checkedout())
        DB_POOL_SIZE.set(pool.size())

    _init_sentry()

    yield

    job_completed_task = getattr(app.state, "job_completed_task", None)
    if job_completed_task is not None:
        job_completed_task.cancel()
        with suppress(asyncio.CancelledError):
            await job_completed_task

    await RabbitMQ.close()
    await close_redis()
    await engine.dispose()
    logger.info("application shutting down")


app = FastAPI(debug=settings.debug, lifespan=lifespan)


def create_app(app_settings=settings) -> FastAPI:
    is_prod = app_settings.environment == "production"
    fastapi_app = FastAPI(
        debug=app_settings.debug,
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    setup_middleware(fastapi_app)
    register_exception_handlers(fastapi_app)
    include_routers(fastapi_app)
    setup_tracing(
        service_name="devflow-api",
        environment=app_settings.environment,
        app=fastapi_app,
        db_engine=engine.sync_engine,
        otel_enabled=app_settings.otel_enabled,
        otlp_endpoint=app_settings.otel_exporter_otlp_endpoint,
    )
    return fastapi_app


app = create_app()
