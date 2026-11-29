import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.crud.job import list_pending
from app.database import Base
from app.rabbitmq import RabbitMQ
from app.service.job import enqueue_login_email, enqueue_welcome_email

engine = create_async_engine(settings.database_url, poolclass=NullPool)
SessionLocal = async_sessionmaker(
    bind=engine, class_=AsyncSession, expire_on_commit=False
)


async def _clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.create_all)


async def test_enqueue_welcome_email_creates_job():
    await _clean_db()
    async with SessionLocal() as session:
        await enqueue_welcome_email(
            session, user_id=1, email="ali@example.com", username="ali"
        )

        pending = await list_pending(session)
        assert len(pending) == 1
        job = pending[0]
        assert job.type == "send_welcome_email"
        assert job.status == "pending"
        assert job.delivery_semantics == "at_least_once"
        assert job.max_retries == 3

        payload = json.loads(job.payload)
        assert payload["user_id"] == 1
        assert payload["email"] == "ali@example.com"
        assert payload["username"] == "ali"


async def test_enqueue_login_email_creates_job():
    await _clean_db()
    async with SessionLocal() as session:
        await enqueue_login_email(
            session, user_id=1, email="ali@example.com", username="ali"
        )

        pending = await list_pending(session)
        assert len(pending) == 1
        job = pending[0]
        assert job.type == "send_login_email"
        assert job.status == "pending"
        assert job.delivery_semantics == "at_least_once"
        assert job.max_retries == 3

        payload = json.loads(job.payload)
        assert payload["user_id"] == 1
        assert payload["email"] == "ali@example.com"
        assert payload["username"] == "ali"


async def test_enqueue_logs_warning_when_publish_returns_false(monkeypatch, caplog):
    await _clean_db()

    async def _fail_publish(queue_name, message):
        return False

    monkeypatch.setattr(RabbitMQ, "publish", _fail_publish)

    async with SessionLocal() as session:
        with caplog.at_level("WARNING"):
            await enqueue_welcome_email(
                session,
                user_id=1,
                email="ali@example.com",
                username="ali",
            )

        pending = await list_pending(session)
        assert len(pending) == 1
        assert "awaiting reconcile" in caplog.text
