"""Database engine, session factory, and the FastAPI session dependency."""

from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

# Explicit naming convention so Alembic autogenerate produces stable,
# readable constraint names instead of database-generated ones.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base shared by every ORM model."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _engine_kwargs() -> dict[str, Any]:
    """Engine options that differ per backend."""
    kwargs: dict[str, Any] = {"echo": settings.sql_echo}

    if settings.is_sqlite:
        # SQLite is single-connection-friendly; allow cross-thread use.
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # Recycle connections before proxies (Heroku/RDS) kill them.
        kwargs.update(pool_pre_ping=True, pool_size=5, max_overflow=10)

    return kwargs


engine: AsyncEngine = create_async_engine(settings.database_url, **_engine_kwargs())

SessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Yield a request-scoped session, rolling back on any error.

    Routes never commit; the service layer owns transaction boundaries so
    multi-step operations stay atomic.
    """
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    """Close pooled connections cleanly on shutdown."""
    await engine.dispose()
