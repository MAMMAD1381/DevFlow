import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.crud import user as user_crud
from app.database import Base, get_db
from app.main import app
from app.rabbitmq import RabbitMQ
from app.redis import _redis_state
from app.security.password import hash_password

engine = create_async_engine(settings.database_url, poolclass=NullPool)


TestSession = async_sessionmaker(bind=engine, expire_on_commit=False)


class _FakeRedisSortedSet:
    """Minimal fake Redis sorted set for rate limiting tests."""

    def __init__(self):
        self._data: dict[str, dict[str, float]] = {}
        self._expiry: dict[str, float] = {}

    async def ping(self):
        return True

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

    async def flushdb(self):
        self._data.clear()
        self._expiry.clear()

    async def close(self):
        pass


@pytest.fixture(autouse=True)
async def redis_setup():
    """Initialize a fake Redis for tests and flush all rate-limit keys before each test."""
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
    resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    return resp.json()["access_token"]


@pytest.fixture
async def auth_headers(client):
    await client.post("/api/v1/auth/signup", json=USER_PAYLOAD)
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": USER_PAYLOAD["email"], "password": USER_PAYLOAD["password"]},
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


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
    resp = await client.post("/api/v1/auth/signup", json=USER_PAYLOAD_2)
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
