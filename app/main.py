import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress

from aio_pika import ExchangeType
from fastapi import FastAPI

from app.cli import create_admin
from app.config import sanitize_database_url, settings
from app.database import SessionLocal, engine, log_pool_stats
from app.exceptions.handlers import register_exception_handlers
from app.logging_config import setup_logging
from app.metrics import DB_POOL_CHECKEDOUT, DB_POOL_SIZE
from app.middleware import setup_middleware
from app.rabbitmq import RabbitMQ
from app.redis import close_redis, init_redis
from app.routes import include_routers
from app.websockets.manager import ConnectionManager

setup_logging()

logger = logging.getLogger(__name__)

JOB_COMPLETED_EXCHANGE = "devflow_job_completed_fanout"

async def _consume_job_completed(app: FastAPI) -> None:
    """Background task: consume job-completed events and push WebSocket notifications."""
    while True:
        channel = None
        try:
            channel = await RabbitMQ.open_channel(prefetch_count=10)
            if channel is None:
                await RabbitMQ.init()
                channel = await RabbitMQ.open_channel(prefetch_count=10)

            if channel is None:
                logger.warning(
                    "rabbitmq unavailable, retrying job-completed consumer in 5s"
                )
                await asyncio.sleep(5)
                continue

            exchange = await channel.declare_exchange(
                JOB_COMPLETED_EXCHANGE, ExchangeType.FANOUT, durable=True
            )
            queue = await channel.declare_queue(
                "", exclusive=True, auto_delete=True
            )
            await queue.bind(exchange)
            async with queue.iterator() as queue_iter:
                async for message in queue_iter:
                    async with message.process():
                        try:
                            payload = json.loads(message.body.decode())
                            user_id = payload.get("user_id")
                            notification = payload.get("notification", {})
                            if user_id is not None:
                                await app.state.manager.push_notification(
                                    user_id, notification
                                )
                                logger.info(
                                    "pushed job-completed notification",
                                    extra={
                                        "user_id": user_id,
                                        "notification": notification,
                                    },
                                )
                        except Exception as e:
                            logger.error(
                                "job-completed consumer error",
                                extra={"error": str(e)},
                            )
        except asyncio.CancelledError:
            logger.info("job-completed consumer cancelled")
            raise
        except Exception as e:
            logger.warning(
                "job-completed consumer disconnected, reconnecting in 5s",
                extra={"error": str(e)},
            )
            await asyncio.sleep(5)
        finally:
            if channel is not None and not channel.is_closed:
                with suppress(Exception):
                    await channel.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize WebSocket connection manager and attach to app state
    app.state.manager = ConnectionManager()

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

    # Seed admin user if credentials are provided via environment variables.
    # Safe to run on every startup — create_admin is idempotent.
        # Admin seeder (bootstrap-only: creates the first admin, never updates it)
    admin_email = settings.seeder_admin_email
    admin_username = settings.seeder_admin_username
    admin_password = settings.seeder_admin_password
    if all([admin_email, admin_username, admin_password]):
        async with SessionLocal() as db:
            await create_admin(
                db,
                email=admin_email,
                username=admin_username,
                password=admin_password,
            )
    else:
        logger.info(
            "admin seeder skipped: SEEDER_ADMIN_EMAIL/USERNAME/PASSWORD not set"
        )

    # Start background consumer for job-completed events (WebSocket notifications)
    app.state.job_completed_task = asyncio.create_task(_consume_job_completed(app))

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

setup_middleware(app)
register_exception_handlers(app)
include_routers(app)
