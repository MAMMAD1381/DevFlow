from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, and_, delete, or_, select, update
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


async def claim_job(
    db: AsyncSession,
    job_id: str,
    *,
    lease_seconds: int = 300,
) -> Job | None:
    """Atomically claim a pending job or reclaim an expired running job.

    Returns None if the job doesn't exist, is already succeeded/failed, is
    actively running within its lease, or exceeded max_retries after timing out.
    """
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=lease_seconds)

    result = await db.execute(
        select(Job)
        .where(Job.id == job_id)
        .where(
            or_(
                Job.status == "pending",
                and_(
                    Job.status == "running",
                    Job.started_at.is_not(None),
                    Job.started_at < cutoff,
                ),
            )
        )
        .with_for_update(skip_locked=True)
    )
    job = result.scalar_one_or_none()
    if job is None:
        return None

    if job.status == "running":
        job.retry_count += 1
        if job.retry_count >= job.max_retries:
            job.status = "failed"
            job.error_message = "worker lease expired (max retries exceeded)"
            job.completed_at = now
            await db.commit()
            return None

    job.status = "running"
    job.started_at = now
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
        .values(
            status="failed", error_message=error_message, completed_at=datetime.now(UTC)
        )
    )
    await db.commit()


async def increment_retry(db: AsyncSession, job_id: str) -> None:
    await db.execute(
        update(Job).where(Job.id == job_id).values(retry_count=Job.retry_count + 1)
    )
    await db.commit()


async def list_pending(db: AsyncSession) -> list[Job]:
    result = await db.execute(
        select(Job).where(Job.status == "pending").order_by(Job.created_at)
    )
    return list(result.scalars().all())


async def recover_stale_running_jobs(
    db: AsyncSession,
    *,
    lease_seconds: int = 300,
) -> list[Job]:
    """Find running jobs past lease_seconds; reset to pending or mark failed."""
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=lease_seconds)

    result = await db.execute(
        select(Job)
        .where(Job.status == "running")
        .where(Job.started_at.is_not(None))
        .where(Job.started_at < cutoff)
        .with_for_update(skip_locked=True)
    )
    stale_jobs = list(result.scalars().all())
    requeued: list[Job] = []

    for job in stale_jobs:
        job.retry_count += 1
        if job.retry_count >= job.max_retries:
            job.status = "failed"
            job.error_message = "worker lease expired (max retries exceeded)"
            job.completed_at = now
        else:
            job.status = "pending"
            job.started_at = None
            requeued.append(job)

    if stale_jobs:
        await db.commit()
    return requeued


async def list_orphaned_pending_jobs(
    db: AsyncSession,
    *,
    older_than_seconds: int = 60,
    max_age_seconds: int = 86400,
) -> list[Job]:
    """Return pending jobs older than older_than_seconds; fail ones past max_age_seconds."""
    now = datetime.now(UTC)
    stale_cutoff = now - timedelta(seconds=older_than_seconds)
    expire_cutoff = now - timedelta(seconds=max_age_seconds)

    result = await db.execute(
        select(Job)
        .where(Job.status == "pending")
        .where(Job.created_at < stale_cutoff)
        .order_by(Job.created_at)
        .with_for_update(skip_locked=True)
    )
    candidates = list(result.scalars().all())
    to_republish: list[Job] = []
    expired_any = False

    for job in candidates:
        created_at = job.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        if created_at < expire_cutoff:
            job.status = "failed"
            job.error_message = "orphaned pending job expired before delivery"
            job.completed_at = now
            expired_any = True
        else:
            to_republish.append(job)

    if expired_any:
        await db.commit()
    return to_republish


async def delete_succeeded_jobs(
    db: AsyncSession,
    *,
    older_than_days: int = 7,
) -> int:
    """Delete succeeded jobs whose completed_at is older than older_than_days."""
    cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
    result = cast(
        CursorResult[Any],
        await db.execute(
            delete(Job)
            .where(Job.status == "succeeded")
            .where(Job.completed_at.is_not(None))
            .where(Job.completed_at <= cutoff)
            .execution_options(synchronize_session=False)
        ),
    )
    await db.commit()
    return int(result.rowcount or 0)
