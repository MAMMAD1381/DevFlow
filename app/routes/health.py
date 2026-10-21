from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def health_live():
    """Liveness check — the process is running."""
    return {"status": "alive"}


@router.get("/health/ready")
async def health_ready(db: Annotated[AsyncSession, Depends(get_db)]):
    """Readiness check — the database is reachable."""
    await db.execute(text("SELECT 1"))
    return {"status": "ready"}
