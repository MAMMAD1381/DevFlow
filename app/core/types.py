"""Custom SQLAlchemy column types.

SQLite has no native timestamp type: it stores datetimes as ISO-8601 *strings*
and hands them back **naive**, even for a column declared ``timezone=True``.
Comparing that against an aware ``datetime.now(UTC)`` raises ``TypeError``.

The standard remedy is to normalize on the way in and re-attach UTC on the
way out, so the application only ever deals with aware UTC values regardless of
backend. Postgres is already correct, but running the same decorator on both
keeps behaviour identical and makes tests on SQLite trustworthy.
"""

from datetime import UTC, datetime

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """A ``DateTime`` that is always timezone-aware UTC in Python."""

    # cache_ok tells SQLAlchemy the decorator is safe to cache in compiled
    # statements; without it every query logs a warning.
    cache_ok = True

    impl = DateTime(timezone=True)

    def process_bind_param(
        self,
        value: datetime | None,
        dialect: Dialect,
    ) -> datetime | None:
        """Normalize to aware UTC before it reaches the driver."""
        if value is None:
            return None
        if value.tzinfo is None:
            # A naive value is assumed to already be UTC.
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(
        self,
        value: datetime | None,
        dialect: Dialect,
    ) -> datetime | None:
        """Re-attach UTC to whatever the driver gave back."""
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
