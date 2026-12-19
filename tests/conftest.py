import json
import time

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.crud import user as user_crud
from app.database import Base, get_db
from app.main import app
from app.models.job import Job
from app.rabbitmq import RabbitMQ
from app.redis import _redis_state
from app.security.password import hash_password

engine = create_async_engine(settings.database_url, poolclass=NullPool)


TestSession = async_sessionmaker(bind=engine, expire_on_commit=False)


class _FakeRedisSortedSet:
    """Minimal fake Redis supporting sorted sets and string KV with TTL for tests."""

    def __init__(self):
        self._data: dict[str, dict[str, float]] = {}
        self._expiry: dict[str, float] = {}
        self._kv: dict[str, str] = {}
        self._kv_expires_at: dict[str, float] = {}

    async def ping(self):
        return True

    def _evict_if_expired(self, key: str) -> None:
        exp = self._kv_expires_at.get(key)
        if exp is not None and time.monotonic() >= exp:
            self._kv.pop(key, None)
            self._kv_expires_at.pop(key, None)

    async def get(self, key: str) -> str | None:
        self._evict_if_expired(key)
        return self._kv.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self._kv[key] = str(value)
        if ex is not None:
            self._kv_expires_at[key] = time.monotonic() + float(ex)
        else:
            self._kv_expires_at.pop(key, None)
        return True

    async def delete(self, *keys: str) -> int:
        deleted = 0
        for key in keys:
            removed = False
            if key in self._kv:
                del self._kv[key]
                removed = True
            self._kv_expires_at.pop(key, None)
            if key in self._data:
                del self._data[key]
                removed = True
            self._expiry.pop(key, None)
            if removed:
                deleted += 1
        return deleted

    async def ttl(self, key: str) -> int:
        self._evict_if_expired(key)
        if key not in self._kv:
            return -2
        exp = self._kv_expires_at.get(key)
        if exp is None:
            return -1
        return max(1, int(exp - time.monotonic()) + 1)

    async def zremrangebyscore(self, key: str, min_score: float, max_score: float):
        if key not in self._data:
            return 0
        to_remove = [
            member
            for member, score in self._data[key].items()
            if min_score <= score <= max_score
        ]
        for member in to_remove:
            del self._data[key][member]
        if not self._data[key]:
            del self._data[key]
        return len(to_remove)

    async def zcard(self, key: str) -> int:
        if key not in self._data:
            return 0
        return len(self._data[key])

    async def zrange(self, key: str, start: int, stop: int, withscores: bool = False):
        if key not in self._data:
            return []
        items = sorted(self._data[key].items(), key=lambda item: (item[1], item[0]))
        n = len(items)
        if start < 0:
            start = max(n + start, 0)
        if stop < 0:
            stop = n + stop
        sliced = items[start : stop + 1] if stop >= 0 else []
        if withscores:
            return sliced
        return [member for member, _score in sliced]

    async def zadd(self, key: str, mapping: dict[str, float]):
        if key not in self._data:
            self._data[key] = {}
        for member, score in mapping.items():
            self._data[key][member] = float(score)

    async def expire(self, key: str, seconds: int):
        self._expiry[key] = seconds
        if key in self._kv:
            self._kv_expires_at[key] = time.monotonic() + float(seconds)

    async def flushdb(self):
        self._data.clear()
        self._expiry.clear()
        self._kv.clear()
        self._kv_expires_at.clear()

    async def close(self):
        pass


async def get_latest_otp(job_type: str, email: str) -> str:
    """Read the latest queued OTP code for a given job type and email."""
    async with TestSession() as session:
        result = await session.execute(
            select(Job).where(Job.type == job_type).order_by(Job.created_at.desc())
        )
        for job in result.scalars().all():
            payload = json.loads(job.payload)
            if str(payload.get("email", "")).lower() == email.lower():
                return str(payload["code"])
    raise AssertionError(f"No queued {job_type} OTP found for {email}")


async def get_latest_signup_otp(email: str) -> str:
    """Read the latest queued signup verification OTP for tests from the jobs table."""
    return await get_latest_otp("send_signup_verification_email", email)


async def get_latest_email_change_otp(email: str) -> str:
    """Read the latest queued email-change verification OTP for tests."""
    return await get_latest_otp("send_email_change_verification_email", email)


async def get_latest_phone_otp(phone: str) -> str:
    """Read the latest queued phone verification OTP for tests."""
    async with TestSession() as session:
        result = await session.execute(
            select(Job)
            .where(Job.type == "send_phone_verification_otp")
            .order_by(Job.created_at.desc())
        )
        for job in result.scalars().all():
            payload = json.loads(job.payload)
            if str(payload.get("phone", "")) == phone:
                return str(payload["code"])
    raise AssertionError(f"No queued phone verification OTP found for {phone}")


async def signup_and_verify(client: AsyncClient, payload: dict):
    """Complete the 2-step email verification signup flow and return the response."""
    signup_resp = await client.post("/api/v1/auth/signup", json=payload)
    if signup_resp.status_code != 202:
        return signup_resp

    code = await get_latest_signup_otp(str(payload["email"]))
    return await client.post(
        "/api/v1/auth/signup/verify",
        json={"email": payload["email"], "code": code},
    )


@pytest.fixture(autouse=True)
async def redis_setup():
    """Initialize a fake Redis for tests and flush all keys before each test."""
    fake = _FakeRedisSortedSet()
    await fake.ping()
    _redis_state["client"] = fake
    yield
    await fake.flushdb()
    await fake.close()
    _redis_state["client"] = None


@pytest.fixture
async def client():
    async def override_get_db():
        async with TestSession() as session:
            yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.create_all)

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
async def token(client):
    resp = await signup_and_verify(client, USER_PAYLOAD)
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.fixture
async def auth_headers(client):
    resp = await signup_and_verify(client, USER_PAYLOAD)
    assert resp.status_code == 200
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


USER_PAYLOAD = {
    "username": "ali",
    "email": "ali@example.com",
    "password": "secret123",
    "phone": "09123456789",
}

WORD_PAYLOAD = {
    "word": "hello",
    "meaning": "hello world",
    "example_sentence": "hello world",
}

USER_PAYLOAD_2 = {
    "username": "reza",
    "email": "reza@example.com",
    "password": "secret456",
    "phone": "09129998877",
}


@pytest.fixture
async def second_auth_headers(client):
    resp = await signup_and_verify(client, USER_PAYLOAD_2)
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


ADMIN_USER_PAYLOAD = {
    "username": "admin_seed",
    "email": "admin@example.com",
    "password": "secret123",
}


@pytest.fixture
async def admin_user(client):
    """Create an admin user directly in the test DB."""
    async with TestSession() as session:
        user = await user_crud.create_user(
            db=session,
            username=ADMIN_USER_PAYLOAD["username"],
            role="admin",
            email=ADMIN_USER_PAYLOAD["email"],
            phone=None,
            password_hash=hash_password(ADMIN_USER_PAYLOAD["password"]),
            email_verified=True,
        )
        await session.commit()
        await session.refresh(user)
        return user


@pytest.fixture
async def admin_headers(client, admin_user):
    """Log in as the admin and return auth headers."""
    resp = await client.post(
        "/api/v1/auth/login",
        json={
            "email": ADMIN_USER_PAYLOAD["email"],
            "password": ADMIN_USER_PAYLOAD["password"],
        },
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def rabbitmq_setup(monkeypatch):
    """Stub RabbitMQ in tests so endpoints do not connect to a real broker."""

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(RabbitMQ, "init", _noop)
    monkeypatch.setattr(RabbitMQ, "close", _noop)
    monkeypatch.setattr(RabbitMQ, "publish", _noop)
    monkeypatch.setattr(RabbitMQ, "publish_fanout", _noop)
