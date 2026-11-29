import logging

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import QueuePool

from app.config import settings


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
