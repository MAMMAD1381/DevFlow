import json

from app.database import Base, SessionLocal, engine
from app.service.job import enqueue_login_email, enqueue_welcome_email


async def _clean_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def test_enqueue_welcome_email_creates_job():
    await _clean_db()
    async with SessionLocal() as session:
        await enqueue_welcome_email(session, email="ali@example.com", username="ali")

        from app.crud.job import list_pending
        pending = await list_pending(session)
        assert len(pending) == 1
        job = pending[0]
        assert job.type == "send_welcome_email"
        assert job.status == "pending"
        assert job.delivery_semantics == "at_least_once"
        assert job.max_retries == 3

        payload = json.loads(job.payload)
        assert payload["email"] == "ali@example.com"
        assert payload["username"] == "ali"


async def test_enqueue_login_email_creates_job():
    await _clean_db()
    async with SessionLocal() as session:
        await enqueue_login_email(session, email="ali@example.com", username="ali")

        from app.crud.job import list_pending
        pending = await list_pending(session)
        assert len(pending) == 1
        job = pending[0]
        assert job.type == "send_login_email"
        assert job.status == "pending"
        assert job.delivery_semantics == "at_least_once"

        payload = json.loads(job.payload)
        assert payload["email"] == "ali@example.com"
        assert payload["username"] == "ali"
