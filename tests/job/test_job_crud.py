import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.crud.job import (
    claim_job,
    complete_job,
    create_job,
    delete_succeeded_jobs,
    fail_job,
    increment_retry,
    list_orphaned_pending_jobs,
    list_pending,
    recover_stale_running_jobs,
)
from app.database import Base
from app.models.job import Job

engine = create_async_engine(settings.database_url, poolclass=NullPool)
SessionLocal = async_sessionmaker(
    bind=engine, class_=AsyncSession, expire_on_commit=False
)


async def _clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.create_all)


async def test_create_job():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
            delivery_semantics="at_least_once",
            max_retries=3,
        )
        assert job.id is not None
        assert job.type == "send_welcome_email"
        assert job.status == "pending"
        assert job.delivery_semantics == "at_least_once"
        assert job.retry_count == 0
        assert job.max_retries == 3
        assert job.created_at is not None


async def test_claim_job_marks_running():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )

        claimed = await claim_job(session, job.id)
        assert claimed is not None
        assert claimed.id == job.id
        assert claimed.status == "running"
        assert claimed.started_at is not None


async def test_claim_job_already_running_returns_none():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )
        await claim_job(session, job.id)

        claimed_again = await claim_job(session, job.id)
        assert claimed_again is None


async def test_complete_job_marks_succeeded():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )
        await claim_job(session, job.id)

        await complete_job(session, job.id)

        pending = await list_pending(session)
        assert len(pending) == 0


async def test_fail_job_marks_failed():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )

        await fail_job(session, job.id, "email API timeout")

        pending = await list_pending(session)
        assert len(pending) == 0


async def test_increment_retry():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
            max_retries=3,
        )

        assert job.retry_count == 0

        await increment_retry(session, job.id)

        result = await session.execute(select(Job).where(Job.id == job.id))
        updated = result.scalar_one()
        assert updated.retry_count == 1


async def test_list_pending_filters_completed():
    await _clean_db()
    async with SessionLocal() as session:
        job1 = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "a@example.com", "username": "a"}),
        )
        job2 = await create_job(
            session,
            type="send_login_email",
            payload=json.dumps({"email": "b@example.com", "username": "b"}),
        )

        await claim_job(session, job1.id)
        await complete_job(session, job1.id)

        pending = await list_pending(session)
        assert len(pending) == 1
        assert pending[0].id == job2.id


async def test_claim_job_does_not_steal_active_running_job():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )
        claimed = await claim_job(session, job.id, lease_seconds=300)
        assert claimed is not None

        second_claim = await claim_job(session, job.id, lease_seconds=300)
        assert second_claim is None


async def test_claim_job_reclaims_expired_running_job():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
            max_retries=3,
        )
        await claim_job(session, job.id)
        job.started_at = datetime.now(UTC) - timedelta(seconds=600)
        await session.commit()

        reclaimed = await claim_job(session, job.id, lease_seconds=300)
        assert reclaimed is not None
        assert reclaimed.status == "running"
        assert reclaimed.retry_count == 1


async def test_claim_job_fails_expired_running_job_at_max_retries():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
            max_retries=1,
        )
        await claim_job(session, job.id)
        job.started_at = datetime.now(UTC) - timedelta(seconds=600)
        await session.commit()

        reclaimed = await claim_job(session, job.id, lease_seconds=300)
        assert reclaimed is None

        async with SessionLocal() as verify_session:
            result = await verify_session.execute(select(Job).where(Job.id == job.id))
            updated = result.scalar_one()
            assert updated.status == "failed"
            assert updated.retry_count == 1
            assert updated.completed_at is not None


async def test_recover_stale_running_jobs_resets_and_fails():
    await _clean_db()
    async with SessionLocal() as session:
        retryable = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "a@example.com", "username": "a"}),
            max_retries=3,
        )
        exhausted = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "b@example.com", "username": "b"}),
            max_retries=1,
        )
        await claim_job(session, retryable.id)
        await claim_job(session, exhausted.id)

        old_time = datetime.now(UTC) - timedelta(seconds=600)
        retryable.started_at = old_time
        exhausted.started_at = old_time
        await session.commit()

        requeued = await recover_stale_running_jobs(session, lease_seconds=300)
        assert [j.id for j in requeued] == [retryable.id]

        async with SessionLocal() as verify_session:
            r1 = await verify_session.execute(select(Job).where(Job.id == retryable.id))
            r2 = await verify_session.execute(select(Job).where(Job.id == exhausted.id))
            j1, j2 = r1.scalar_one(), r2.scalar_one()
            assert j1.status == "pending"
            assert j1.started_at is None
            assert j1.retry_count == 1
            assert j2.status == "failed"
            assert j2.retry_count == 1


async def test_list_orphaned_pending_jobs_returns_stale_and_expires_ancient():
    await _clean_db()
    async with SessionLocal() as session:
        fresh = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "fresh@example.com", "username": "f"}),
        )
        orphaned = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "orphan@example.com", "username": "o"}),
        )
        ancient = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ancient@example.com", "username": "a"}),
        )

        now = datetime.now(UTC)
        orphaned.created_at = now - timedelta(seconds=120)
        ancient.created_at = now - timedelta(hours=25)
        await session.commit()

        result = await list_orphaned_pending_jobs(
            session, older_than_seconds=60, max_age_seconds=86400
        )
        assert [j.id for j in result] == [orphaned.id]

        async with SessionLocal() as verify_session:
            fresh_row = (
                await verify_session.execute(select(Job).where(Job.id == fresh.id))
            ).scalar_one()
            ancient_row = (
                await verify_session.execute(select(Job).where(Job.id == ancient.id))
            ).scalar_one()
            assert fresh_row.status == "pending"
            assert ancient_row.status == "failed"
            assert ancient_row.completed_at is not None


async def test_delete_succeeded_jobs_removes_only_old_succeeded():
    await _clean_db()
    async with SessionLocal() as session:
        old_done = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "a@example.com", "username": "a"}),
        )
        recent_done = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "b@example.com", "username": "b"}),
        )
        old_failed = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "c@example.com", "username": "c"}),
        )

        now = datetime.now(UTC)
        await complete_job(session, old_done.id)
        await complete_job(session, recent_done.id)
        await fail_job(session, old_failed.id, "boom")

        old_done_row = (
            await session.execute(select(Job).where(Job.id == old_done.id))
        ).scalar_one()
        old_failed_row = (
            await session.execute(select(Job).where(Job.id == old_failed.id))
        ).scalar_one()
        old_done_row.completed_at = now - timedelta(days=10)
        old_failed_row.completed_at = now - timedelta(days=10)
        await session.commit()

        deleted = await delete_succeeded_jobs(session, older_than_days=7)
        assert deleted == 1

        remaining_ids = set((await session.execute(select(Job.id))).scalars().all())
        assert remaining_ids == {recent_done.id, old_failed.id}
