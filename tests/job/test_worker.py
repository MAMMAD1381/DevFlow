import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.crud.job import create_job
from app.database import Base
from app.models.job import Job
from app.worker import process_job

engine = create_async_engine(settings.database_url, poolclass=NullPool)
SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def _clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def test_process_job_success_marks_succeeded():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )

        import app.worker as worker_module
        original = worker_module.send_welcome_email
        async def _mock_send(email, username):
            return None
        worker_module.send_welcome_email = _mock_send

        try:
            result = await process_job(
                session,
                {"job_id": job.id, "type": job.type, "payload": json.loads(job.payload)},
            )
            assert result is True

            result_q = await session.execute(select(Job).where(Job.id == job.id))
            updated = result_q.scalar_one()
            assert updated.status == "succeeded"
        finally:
            worker_module.send_welcome_email = original


async def test_process_job_failure_increments_retry():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
            max_retries=2,
        )

        import app.worker as worker_module
        original = worker_module.send_welcome_email
        async def _mock_send(email, username):
            raise Exception("API down")
        worker_module.send_welcome_email = _mock_send

        try:
            result = await process_job(
                session,
                {"job_id": job.id, "type": job.type, "payload": json.loads(job.payload)},
            )
            assert result is False

            # First failure: retry_count=1, status=pending (ready for retry)
            result_q = await session.execute(select(Job).where(Job.id == job.id))
            updated = result_q.scalar_one()
            assert updated.retry_count == 1
            assert updated.status == "pending"

            result = await process_job(
                session,
                {"job_id": job.id, "type": job.type, "payload": json.loads(job.payload)},
            )
            assert result is True

            # Second failure: max retries reached, job failed
            # Use fresh session to avoid identity map caching
            async with SessionLocal() as verify_session:
                result_q = await verify_session.execute(select(Job).where(Job.id == job.id))
                updated = result_q.scalar_one()
                assert updated.status == "failed"
                assert updated.error_message == "API down"
                assert updated.retry_count == 2
        finally:
            worker_module.send_welcome_email = original


async def test_process_job_unknown_type_fails():
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="unknown_type",
            payload=json.dumps({}),
        )

        result = await process_job(session, {"job_id": job.id, "type": job.type, "payload": {}})
        assert result is True

        result_q = await session.execute(select(Job).where(Job.id == job.id))
        updated = result_q.scalar_one()
        assert updated.status == "failed"
        assert "unknown job type" in updated.error_message


async def test_process_job_missing_job_id_acks():
    result = await process_job(None, {"type": "send_welcome_email", "payload": {}})
    assert result is True
