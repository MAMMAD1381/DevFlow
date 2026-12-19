import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.crud.job import create_job
from app.database import Base
from app.models.job import Job
from app.worker import process_job

engine = create_async_engine(settings.database_url, poolclass=NullPool)
SessionLocal = async_sessionmaker(
    bind=engine, class_=AsyncSession, expire_on_commit=False
)


async def _clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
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
                {
                    "job_id": job.id,
                    "type": job.type,
                    "payload": json.loads(job.payload),
                },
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
                {
                    "job_id": job.id,
                    "type": job.type,
                    "payload": json.loads(job.payload),
                },
            )
            assert result is False

            # First failure: retry_count=1, status=pending (ready for retry)
            result_q = await session.execute(select(Job).where(Job.id == job.id))
            updated = result_q.scalar_one()
            assert updated.retry_count == 1
            assert updated.status == "pending"

            result = await process_job(
                session,
                {
                    "job_id": job.id,
                    "type": job.type,
                    "payload": json.loads(job.payload),
                },
            )
            assert result is True

            # Second failure: max retries reached, job failed
            # Use fresh session to avoid identity map caching
            async with SessionLocal() as verify_session:
                result_q = await verify_session.execute(
                    select(Job).where(Job.id == job.id)
                )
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

        result = await process_job(
            session, {"job_id": job.id, "type": job.type, "payload": {}}
        )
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
        return payload.get("job_id") != "2"

    monkeypatch.setattr(worker_module, "SessionLocal", _FakeSessionCtx)
    monkeypatch.setattr(worker_module, "process_job", _fake_process_job)

    assert await worker_module._handle_message({"job_id": "1"}) is True
    assert await worker_module._handle_message({"job_id": "2"}) is False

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

        row = (await session.execute(select(Job).where(Job.id == job.id))).scalar_one()
        assert row.status == "succeeded"
        assert row.retry_count == 1
        assert sent_calls == [("ali@example.com", "ali")]


async def test_worker_loop_recovers_reconnects_and_cancels(monkeypatch):
    import app.worker as worker_module

    real_sleep = asyncio.sleep
    init_calls = 0
    recover_calls = 0
    reconcile_calls = 0
    consume_calls = 0
    second_pass = asyncio.Event()

    async def _fake_init():
        nonlocal init_calls
        init_calls += 1

    async def _fake_recover():
        nonlocal recover_calls
        recover_calls += 1
        return 0

    async def _fake_reconcile():
        nonlocal reconcile_calls
        reconcile_calls += 1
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
    monkeypatch.setattr(worker_module, "reconcile_pending_jobs", _fake_reconcile)
    monkeypatch.setattr(worker_module.RabbitMQ, "consume", _fake_consume)
    monkeypatch.setattr(worker_module.asyncio, "sleep", _fast_sleep)

    task = asyncio.create_task(worker_module.worker_loop())
    await asyncio.wait_for(second_pass.wait(), timeout=1.0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert init_calls == 2
    assert recover_calls == 2
    assert reconcile_calls == 2
    assert consume_calls == 2


async def test_reconcile_pending_jobs_republishes_orphaned(monkeypatch):
    await _clean_db()
    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "ali@example.com", "username": "ali"}),
        )
        job.created_at = datetime.now(UTC) - timedelta(seconds=120)
        await session.commit()

    import app.worker as worker_module

    published = []

    async def _fake_publish(queue_name, message):
        published.append((queue_name, message))
        return True

    monkeypatch.setattr(worker_module, "SessionLocal", SessionLocal)
    monkeypatch.setattr(worker_module.RabbitMQ, "publish", _fake_publish)

    count = await worker_module.reconcile_pending_jobs(older_than_seconds=60)
    assert count == 1
    assert published == [(worker_module.QUEUE_NAME, {"job_id": str(job.id)})]


async def test_run_periodic_cleanup_deletes_expired_tokens_and_old_jobs(monkeypatch):
    await _clean_db()
    import app.worker as worker_module
    from app.crud.job import complete_job
    from app.crud.refresh_token import create_refresh_token
    from app.crud.user import create_user
    from app.models.refresh_token import RefreshToken

    async with SessionLocal() as session:
        user = await create_user(
            session,
            username="cleanup_user",
            role="user",
            email="cleanup@example.com",
            phone=None,
            password_hash="hash",
        )
        now = datetime.now(UTC)
        await create_refresh_token(
            session,
            user_id=user.id,
            token_hash="expired_hash",
            family_id="fam1",
            expires_at=now - timedelta(days=1),
        )
        await create_refresh_token(
            session,
            user_id=user.id,
            token_hash="active_hash",
            family_id="fam2",
            expires_at=now + timedelta(days=1),
        )

        old_job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "old@example.com", "username": "old"}),
        )
        recent_job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "new@example.com", "username": "new"}),
        )
        await complete_job(session, old_job.id)
        await complete_job(session, recent_job.id)
        old_row = (
            await session.execute(select(Job).where(Job.id == old_job.id))
        ).scalar_one()
        old_row.completed_at = now - timedelta(days=10)
        await session.commit()

    monkeypatch.setattr(worker_module, "SessionLocal", SessionLocal)
    expired_tokens, deleted_jobs = await worker_module.run_periodic_cleanup(
        succeeded_retention_days=7
    )
    assert (expired_tokens, deleted_jobs) == (1, 1)

    async with SessionLocal() as verify_session:
        token_hashes = (
            (await verify_session.execute(select(RefreshToken.token_hash)))
            .scalars()
            .all()
        )
        job_ids = (await verify_session.execute(select(Job.id))).scalars().all()
        assert token_hashes == ["active_hash"]
        assert job_ids == [recent_job.id]


async def test_maintenance_loop_runs_reconcile_and_cleanup(monkeypatch):
    import app.worker as worker_module

    calls = {"recover": 0, "reconcile": 0, "cleanup": 0}
    cleanup_done = asyncio.Event()

    async def _recover():
        calls["recover"] += 1
        return 0

    async def _reconcile():
        calls["reconcile"] += 1
        return 0

    async def _cleanup():
        calls["cleanup"] += 1
        cleanup_done.set()
        return (0, 0)

    monkeypatch.setattr(worker_module, "recover_stale_jobs", _recover)
    monkeypatch.setattr(worker_module, "reconcile_pending_jobs", _reconcile)
    monkeypatch.setattr(worker_module, "run_periodic_cleanup", _cleanup)

    stop_event = asyncio.Event()
    task = asyncio.create_task(
        worker_module._maintenance_loop(
            stop_event, interval_seconds=0.01, cleanup_every_n_cycles=2
        )
    )
    await asyncio.wait_for(cleanup_done.wait(), timeout=1.0)
    stop_event.set()
    await task

    assert calls["recover"] >= 2
    assert calls["reconcile"] >= 2
    assert calls["cleanup"] >= 1


async def test_process_job_permanent_email_error_fails_immediately_without_retry(
    monkeypatch,
):
    await _clean_db()
    import app.worker as worker_module
    from app.service.notification import EmailDeliveryError

    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_welcome_email",
            payload=json.dumps({"email": "bad@example.com", "username": "bad"}),
            max_retries=3,
        )

        async def _permanent_fail(email, username):
            raise EmailDeliveryError("550 mailbox unavailable", permanent=True)

        monkeypatch.setattr(worker_module, "send_welcome_email", _permanent_fail)

        result = await process_job(session, {"job_id": job.id})
        assert result is True  # ack immediately, do not requeue

        async with SessionLocal() as verify_session:
            row = (
                await verify_session.execute(select(Job).where(Job.id == job.id))
            ).scalar_one()
            assert row.status == "failed"
            assert row.retry_count == 0
            assert "550 mailbox unavailable" in (row.error_message or "")


async def test_process_job_signup_verification_redacts_otp_and_skips_fanout(
    monkeypatch,
):
    await _clean_db()
    import app.worker as worker_module

    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_signup_verification_email",
            payload=json.dumps(
                {
                    "email": "ali@example.com",
                    "username": "ali",
                    "code": "654321",
                    "expire_minutes": 15,
                }
            ),
        )

        called_with = []
        published = []

        async def _mock_send(email, username, code, expire_minutes):
            called_with.append((email, username, code, expire_minutes))
            return True

        async def _mock_publish_fanout(exchange_name, message):
            published.append((exchange_name, message))

        monkeypatch.setattr(worker_module, "send_signup_verification_email", _mock_send)
        monkeypatch.setattr(
            worker_module.RabbitMQ, "publish_fanout", _mock_publish_fanout
        )

        result = await process_job(session, {"job_id": job.id})
        assert result is True
        assert called_with == [("ali@example.com", "ali", "654321", 15)]
        assert published == []

        row = (await session.execute(select(Job).where(Job.id == job.id))).scalar_one()
        assert row.status == "succeeded"
        stored = json.loads(row.payload)
        assert stored["code"] == "[REDACTED]"


async def test_process_job_email_change_verification_redacts_otp_and_skips_fanout(
    monkeypatch,
):
    await _clean_db()
    import app.worker as worker_module

    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_email_change_verification_email",
            payload=json.dumps(
                {
                    "user_id": 7,
                    "email": "newali@example.com",
                    "username": "ali",
                    "code": "987654",
                    "expire_minutes": 10,
                }
            ),
        )

        called_with = []
        published = []

        async def _mock_send(email, username, code, expire_minutes):
            called_with.append((email, username, code, expire_minutes))
            return True

        async def _mock_publish_fanout(exchange_name, message):
            published.append((exchange_name, message))

        monkeypatch.setattr(
            worker_module, "send_email_change_verification_email", _mock_send
        )
        monkeypatch.setattr(
            worker_module.RabbitMQ, "publish_fanout", _mock_publish_fanout
        )

        result = await process_job(session, {"job_id": job.id})
        assert result is True
        assert called_with == [("newali@example.com", "ali", "987654", 10)]
        assert published == []

        row = (await session.execute(select(Job).where(Job.id == job.id))).scalar_one()
        assert row.status == "succeeded"
        stored = json.loads(row.payload)
        assert stored["code"] == "[REDACTED]"


async def test_process_job_phone_verification_redacts_otp_and_skips_fanout(
    monkeypatch,
):
    await _clean_db()
    import app.worker as worker_module

    async with SessionLocal() as session:
        job = await create_job(
            session,
            type="send_phone_verification_otp",
            payload=json.dumps(
                {
                    "user_id": 7,
                    "email": "ali@example.com",
                    "username": "ali",
                    "phone": "09123456789",
                    "code": "246810",
                    "expire_minutes": 15,
                }
            ),
        )

        called_with = []
        published = []

        async def _mock_send(**kwargs):
            called_with.append(kwargs)
            return True

        async def _mock_publish_fanout(exchange_name, message):
            published.append((exchange_name, message))

        monkeypatch.setattr(worker_module, "send_phone_verification_otp", _mock_send)
        monkeypatch.setattr(
            worker_module.RabbitMQ, "publish_fanout", _mock_publish_fanout
        )

        result = await process_job(session, {"job_id": job.id})
        assert result is True
        assert called_with == [
            {
                "phone": "09123456789",
                "code": "246810",
                "expire_minutes": 15,
                "email": "ali@example.com",
                "username": "ali",
            }
        ]
        assert published == []

        row = (await session.execute(select(Job).where(Job.id == job.id))).scalar_one()
        assert row.status == "succeeded"
        stored = json.loads(row.payload)
        assert stored["code"] == "[REDACTED]"


async def test_process_job_sms_error_permanent_vs_transient(monkeypatch):
    await _clean_db()
    import app.worker as worker_module
    from app.service.sms import SmsDeliveryError

    async with SessionLocal() as session:
        perm_job = await create_job(
            session,
            type="send_phone_verification_otp",
            payload=json.dumps(
                {
                    "phone": "09123456789",
                    "code": "111222",
                    "expire_minutes": 15,
                }
            ),
            max_retries=3,
        )
        trans_job = await create_job(
            session,
            type="send_phone_verification_otp",
            payload=json.dumps(
                {
                    "phone": "09123456780",
                    "code": "333444",
                    "expire_minutes": 15,
                }
            ),
            max_retries=3,
        )

        async def _fail_send(**kwargs):
            if kwargs["phone"] == "09123456789":
                raise SmsDeliveryError("invalid pattern", permanent=True)
            raise SmsDeliveryError("gateway timeout", permanent=False)

        monkeypatch.setattr(worker_module, "send_phone_verification_otp", _fail_send)

        assert await process_job(session, {"job_id": perm_job.id}) is True
        assert await process_job(session, {"job_id": trans_job.id}) is False

        async with SessionLocal() as verify_session:
            perm_row = (
                await verify_session.execute(select(Job).where(Job.id == perm_job.id))
            ).scalar_one()
            trans_row = (
                await verify_session.execute(select(Job).where(Job.id == trans_job.id))
            ).scalar_one()
            assert perm_row.status == "failed"
            assert perm_row.retry_count == 0
            assert trans_row.status == "pending"
            assert trans_row.retry_count == 1
