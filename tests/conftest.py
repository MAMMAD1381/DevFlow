import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.middleware.rate_limit import RateLimitMiddleware

engine = create_async_engine(settings.database_url, poolclass=NullPool)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

TestSession = async_sessionmaker(bind=engine, expire_on_commit=False)

def _find_rate_limit_middleware(app):
    stack = app.middleware_stack
    while hasattr(stack, "app"):
        if isinstance(stack, RateLimitMiddleware):
            return stack
        stack = stack.app
    return None

@pytest.fixture(autouse=True)
def clear_rate_limits():
    mw = _find_rate_limit_middleware(app)
    if mw is not None:
        mw.clear()

@pytest.fixture
async def client():
    async def override_get_db():
        async with TestSession() as session:
            yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
async def token(client):
    resp = await client.post("/auth/signup", json=VALID_PAYLOAD)
    return resp.json()["access_token"]


@pytest.fixture
async def auth_headers(client):
    await client.post("/auth/signup", json=VALID_PAYLOAD)
    resp = await client.post(
        "/auth/login",
        json={"email": VALID_PAYLOAD["email"], "password": VALID_PAYLOAD["password"]},
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


VALID_PAYLOAD = {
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

SECOND_PAYLOAD = {
    "username": "reza",
    "email": "reza@example.com",
    "password": "secret456",
    "phone": "09129998877",
}


@pytest.fixture
async def second_auth_headers(client):
    resp = await client.post("/auth/signup", json=SECOND_PAYLOAD)
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}
