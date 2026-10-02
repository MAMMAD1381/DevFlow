"""Liveness and readiness probes."""

from fastapi import APIRouter

from app.database import engine

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness probe")
async def health() -> dict[str, str]:
    """Process is up. Deliberately does not touch the database."""
    return {"status": "ok"}


@router.get("/health/ready", summary="Readiness probe")
async def readiness() -> dict[str, str]:
    """Process is up *and* the database answers.

    ``SELECT 1`` is the cheapest statement that still exercises a real
    connection from the pool, so a dead or exhausted pool fails here.
    """
    async with engine.connect() as connection:
        await connection.exec_driver_sql("SELECT 1")
    return {"status": "ready"}
