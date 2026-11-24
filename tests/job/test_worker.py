import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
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


async def test_handle_message_opens_fresh_session_per_message(monkeypatch):
    import app.worker as worker_module

    opened_sessions = 0
    processed_payloads = []

    class _FakeSessionCtx:
        async def __aenter__(self):
            nonlocal opened_sessions
            opened_sessions += 1
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    async def _fake_process_job(db, payload):
        processed_payloads.append((db, payload))
        return True

    monkeypatch.setattr(worker_module, "SessionLocal", _FakeSessionCtx)
    monkeypatch.setattr(worker_module, "process_job", _fake_process_job)

    await worker_module._handle_message({"job_id": "1"})
    await worker_module._handle_message({"job_id": "2"})

    assert opened_sessions == 2
    assert processed_payloads[0][0] is not processed_payloads[1][0]

async def test_process_job_login_email_succeeds(monkeypatch):
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_login_email",
            payload=json.dumps(
                {"user_id": 1, "email": "ali@example.com", "username": "ali"}
            ),
        )

        import app.worker as worker_module

        called_with = []
        published = []

        async def _mock_send(email, username):
            called_with.append((email, username))

        async def _mock_publish_fanout(exchange_name, message):
            published.append((exchange_name, message))

        monkeypatch.setattr(worker_module, "send_login_email", _mock_send)
        monkeypatch.setattr(
            worker_module.RabbitMQ, "publish_fanout", _mock_publish_fanout
        )

        result = await process_job(session, {"job_id": job.id})
        assert result is True
        assert called_with == [("ali@example.com", "ali")]
        assert len(published) == 1

        result_q = await session.execute(select(Job).where(Job.id == job.id))
        assert result_q.scalar_one().status == "succeeded"

async def test_process_job_duplicate_delivery_is_skipped(monkeypatch):
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )

        import app.worker as worker_module

        sent_calls = []

        async def _mock_send(email, username):
            sent_calls.append((email, username))

        monkeypatch.setattr(worker_module, "send_welcome_email", _mock_send)

        payload = {"job_id": job.id}
        first = await process_job(session, payload)
        duplicate = await process_job(session, payload)

        assert first is True
        assert duplicate is True
        assert sent_calls == [("ali@example.com", "ali")]


async def test_process_job_partial_failure_keeps_job_succeeded(monkeypatch):
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps(
                {"email": "ali@example.com", "username": "ali", "user_id": 7}
            ),
            max_retries=3,
        )

        import app.worker as worker_module

        async def _mock_send(email, username):
            return None

        async def _broken_publish(queue_name, message):
            raise RuntimeError("broker connection lost")

        monkeypatch.setattr(worker_module, "send_welcome_email", _mock_send)
        monkeypatch.setattr(worker_module.RabbitMQ, "publish_fanout", _broken_publish)

        result = await process_job(session, {"job_id": job.id})
        assert result is True

        async with SessionLocal() as verify_session:
            row = (
                await verify_session.execute(select(Job).where(Job.id == job.id))
            ).scalar_one()
            assert row.status == "succeeded"
            assert row.retry_count == 0
            assert row.error_message is None


async def test_recover_stale_jobs_republishes_and_completes(monkeypatch):
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
            max_retries=3,
        )
        job.status = "running"
        job.started_at = datetime.now(UTC) - timedelta(seconds=600)
        await session.commit()

    import app.worker as worker_module

    published = []
    sent_calls = []

    async def _fake_publish(queue_name, message):
        published.append((queue_name, message))

    async def _mock_send(email, username):
        sent_calls.append((email, username))

    monkeypatch.setattr(worker_module, "SessionLocal", SessionLocal)
    monkeypatch.setattr(worker_module.RabbitMQ, "publish", _fake_publish)
    monkeypatch.setattr(worker_module, "send_welcome_email", _mock_send)

    recovered = await worker_module.recover_stale_jobs(lease_seconds=300)
    assert recovered == 1
    assert published == [(worker_module.QUEUE_NAME, {"job_id": str(job.id)})]

    async with SessionLocal() as session:
        result = await process_job(session, published[0][1])
        assert result is True

        row = (
            await session.execute(select(Job).where(Job.id == job.id))
        ).scalar_one()
        assert row.status == "succeeded"
        assert row.retry_count == 1
        assert sent_calls == [("ali@example.com", "ali")]


async def test_worker_loop_recovers_reconnects_and_cancels(monkeypatch):
    import app.worker as worker_module

    real_sleep = asyncio.sleep
    init_calls = 0
    recover_calls = 0
    consume_calls = 0
    second_pass = asyncio.Event()

    async def _fake_init():
        nonlocal init_calls
        init_calls += 1

    async def _fake_recover():
        nonlocal recover_calls
        recover_calls += 1
        return 0

    async def _fake_consume(queue_name, callback):
        nonlocal consume_calls
        consume_calls += 1
        if consume_calls == 1:
            return
        second_pass.set()
        await real_sleep(10)

    async def _fast_sleep(_seconds):
        await real_sleep(0)

    monkeypatch.setattr(worker_module.RabbitMQ, "init", _fake_init)
    monkeypatch.setattr(worker_module.RabbitMQ, "get_channel", object)
    monkeypatch.setattr(worker_module, "recover_stale_jobs", _fake_recover)
    monkeypatch.setattr(worker_module.RabbitMQ, "consume", _fake_consume)
    monkeypatch.setattr(worker_module.asyncio, "sleep", _fast_sleep)

    task = asyncio.create_task(worker_module.worker_loop())
    await asyncio.wait_for(second_pass.wait(), timeout=1.0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert init_calls == 2
    assert recover_calls == 2
    assert consume_calls == 2