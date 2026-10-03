"""Liveness and readiness probes."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness probe")
async def health() -> dict[str, str]:
    """Process is up. Deliberately does not touch the database.

    If this check touched the DB, a brief database outage would fail the
    container health probe and trigger a restart of every instance, turning a
    small dependency problem into a full outage.
    """
    return {"status": "ok"}


@router.get("/health/ready", summary="Readiness probe")
async def readiness(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    """Process is up *and* the database answers.

    Uses the injectable session rather than the module-level engine, so tests
    can exercise this through the same override as every other route instead
    of reaching for the real database.

    ``SELECT 1`` is the cheapest statement that still forces a real connection
    from the pool, so a dead or exhausted pool fails here.
    """
    from sqlalchemy import text

    await db.execute(text("SELECT 1"))
    return {"status": "ready"}
