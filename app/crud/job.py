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


async def get_job(db: AsyncSession, job_id: str) -> Job | None:
    """Get a job by ID."""
    result = await db.execute(select(Job).where(Job.id == job_id))
    return result.scalar_one_or_none()


async def claim_job(db: AsyncSession, job_id: str) -> Job | None:
    """Atomically claim a specific pending job: mark it running and return it.
    
    Returns None if job doesn't exist or is not pending (already claimed by another worker).
    """
    result = await db.execute(
        select(Job)
        .where(Job.id == job_id)
        .where(Job.status == "pending")
        .with_for_update(skip_locked=True)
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