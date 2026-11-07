from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import Job


async def create_job(
    db: AsyncSession,
    *,
    type: str,
    payload: str,
    delivery_semantics: str = "at_least_once",
    max_retries: int = 3,
) -> Job:
    job = Job(
        type=type,
        payload=payload,
        delivery_semantics=delivery_semantics,
        max_retries=max_retries,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def claim_job(db: AsyncSession) -> Job | None:
    """Atomically claim a pending job: mark it running and return it."""
    result = await db.execute(
        select(Job).where(Job.status == "pending").order_by(Job.created_at).limit(1)
    )
    job = result.scalar_one_or_none()
    if job is None:
        return None
    job.status = "running"
    job.started_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(job)
    return job


async def complete_job(db: AsyncSession, job_id: str) -> None:
    await db.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(status="succeeded", completed_at=datetime.now(UTC))
    )
    await db.commit()


async def fail_job(db: AsyncSession, job_id: str, error_message: str) -> None:
    await db.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(status="failed", error_message=error_message, completed_at=datetime.now(UTC))
    )
    await db.commit()


async def increment_retry(db: AsyncSession, job_id: str) -> None:
    await db.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(retry_count=Job.retry_count + 1)
    )
    await db.commit()


async def list_pending(db: AsyncSession) -> list[Job]:
    result = await db.execute(
        select(Job).where(Job.status == "pending").order_by(Job.created_at)
    )
    return list(result.scalars().all())