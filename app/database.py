import logging

from sqlalchemy import Engine, event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import Pool, QueuePool

from app.config import settings
from app.metrics import DB_POOL_CHECKEDOUT, DB_POOL_MAX_OVERFLOW, DB_POOL_SIZE


class Base(DeclarativeBase):
    pass


engine = create_async_engine(
    settings.database_url,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout,
    pool_recycle=settings.db_pool_recycle,
)


SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


logger = logging.getLogger(__name__)


def sync_pool_metrics(
    target_pool: Pool | None = None,
    *,
    checkedout_delta: int = 0,
) -> None:
    """Sync SQLAlchemy QueuePool size, overflow capacity, and checked-out gauges."""
    pool = engine.pool if target_pool is None else target_pool
    if isinstance(pool, QueuePool):
        checkedout = max(0, pool.checkedout() + checkedout_delta)
        max_overflow = max(0, int(getattr(pool, "_max_overflow", 0)))
        DB_POOL_CHECKEDOUT.set(checkedout)
        DB_POOL_SIZE.set(pool.size())
        DB_POOL_MAX_OVERFLOW.set(max_overflow)


def attach_pool_metric_listeners(
    target: Engine | Pool,
    target_pool: Pool | None = None,
) -> None:
    """Attach checkout and checkin event hooks to keep pool gauges current."""

    @event.listens_for(target, "checkout")
    def _on_pool_checkout(dbapi_conn, connection_record, connection_proxy) -> None:
        sync_pool_metrics(target_pool)

    @event.listens_for(target, "checkin")
    def _on_pool_checkin(dbapi_conn, connection_record) -> None:
        # SQLAlchemy dispatches "checkin" right before _return_conn() decrements
        # checkedout(), so subtract 1 to reflect the post-checkin pool state.
        sync_pool_metrics(target_pool, checkedout_delta=-1)


attach_pool_metric_listeners(engine.sync_engine)


def log_pool_stats() -> None:
    """Log current connection pool statistics."""
    try:
        pool = engine.pool
        if isinstance(pool, QueuePool):
            logger.info(
                "database pool stats: size=%d, checkedin=%d, checkedout=%d, overflow=%d",
                pool.size(),
                pool.checkedin(),
                pool.checkedout(),
                pool.overflow(),
            )
    except Exception:
        logger.warning("could not retrieve database pool stats", exc_info=True)


async def get_db():
    async with SessionLocal() as session:
        yield session
