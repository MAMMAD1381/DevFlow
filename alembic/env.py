"""Alembic environment, wired for async SQLAlchemy.

The key detail: Alembic itself is synchronous, so the async engine is created
here and every statement is pushed through ``connection.run_sync``. The old
synchronous ``engine_from_config`` in this file would break against asyncpg.
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import async_engine_from_config

import app.models  # noqa: F401
from alembic import context
from app.core.config import settings
from app.core.types import UTCDateTime

# Importing app.models registers every model on Base.metadata, which is what
# autogenerate compares the live database against.
from app.database import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def render_item(type_: str, obj: object, autogen_context: object) -> str | bool:
    """Render custom column types as importable names, not dotted paths.

    Without this, autogenerate writes ``app.core.types.UTCDateTime(...)`` into
    the migration. Migrations do not import the application, so that line
    raises NameError at upgrade time. Importing the type and rendering its
    bare name keeps the generated migration self-contained.
    """
    if type_ == "type" and isinstance(obj, UTCDateTime):
        autogen_context.imports.add("from app.core.types import UTCDateTime")  # type: ignore[attr-defined]
        return "UTCDateTime"
    # Returning False tells Alembic to use its default rendering.
    return False


# env.py owns the URL so exactly one place knows how to reach the database.
# alembic.ini keeps a placeholder for offline mode.
config.set_main_option("sqlalchemy.url", settings.database_url)


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting (``alembic upgrade head --sql``)."""
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=settings.is_sqlite,
        render_item=render_item,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Apply migrations on a synchronous connection handed down by run_sync."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        # SQLite cannot ALTER most columns in place; batch mode rebuilds the table.
        render_as_batch=connection.dialect.name == "sqlite",
        render_item=render_item,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine and drive it through run_sync."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
