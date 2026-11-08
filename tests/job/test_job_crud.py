import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.crud.job import (
    claim_job,
    complete_job,
    create_job,
    fail_job,
    increment_retry,
    list_pending,
)
from app.database import Base
from app.models.job import Job

engine = create_async_engine(settings.database_url, poolclass=NullPool)
SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def _clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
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
        job1 = await create_job(session, type="send_welcome_email", payload=json.dumps({"email": "a@example.com", "username": "a"}))
        job2 = await create_job(session, type="send_login_email", payload=json.dumps({"email": "b@example.com", "username": "b"}))

        await claim_job(session, job1.id)
        await complete_job(session, job1.id)

        pending = await list_pending(session)
        assert len(pending) == 1
        assert pending[0].id == job2.id
