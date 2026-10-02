"""Test configuration.

Tests run against an in-memory SQLite database, created fresh per test, and
the app's ``get_db`` dependency is overridden to hand out that session. No
real server and no real network are involved.
"""

import asyncio
from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models.user import User
from app.schemas.user import UserCreate
from app.security.password import hash_password
from app.services import auth as auth_service

# In-memory SQLite with a StaticPool so every session shares one connection,
# which is what lets the schema persist for the duration of a test.
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop() -> Iterator[asyncio.AbstractEventLoop]:
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[object]:
    test_engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield test_engine

    await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session(engine: object) -> AsyncIterator[AsyncSession]:
    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """An HTTP client wired to the app in-process."""

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def user(db_session: AsyncSession) -> User:
    return await auth_service.signup(
        db_session,
        UserCreate(
            username="testuser",
            email="test@example.com",
            password="correct horse battery",
        ),
    )


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient, user: User) -> dict[str, str]:
    """A valid bearer header for an already-created user."""
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "correct horse battery"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest_asyncio.fixture
async def user_factory(db_session: AsyncSession) -> AsyncIterator[object]:
    """Create users on demand without the uniqueness constraints colliding."""

    async def _make(
        *,
        username: str = "alice",
        email: str = "alice@example.com",
        password: str = "correct horse battery",
        is_active: bool = True,
    ) -> User:
        created = await auth_service.signup(
            db_session,
            UserCreate(username=username, email=email, password=password),
        )
        if not is_active:
            created.is_active = False
            await db_session.commit()
        return created

    yield _make


@pytest.fixture
def password_hash() -> str:
    return hash_password("correct horse battery")
