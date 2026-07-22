"""
Shared test fixtures for all tests.
"""

import os
import uuid
from typing import AsyncGenerator, Dict


def _use_host_services_for_tests() -> None:
    """Use Docker's published service ports when tests run on the host."""
    os.environ["DATABASE_URL"] = (
        "postgresql+asyncpg://assistant_user:assistant_password@localhost:5432/assistant_db"
    )
    os.environ["REDIS_URL"] = "redis://localhost:6379/0"
    os.environ["QDRANT_URL"] = "http://localhost:6333"


_use_host_services_for_tests()

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.redis import init_redis, close_redis
from app.core.qdrant import init_qdrant, close_qdrant
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.user import User
from app.models.document import Document, DocumentChunk
from app.models.conversation import Conversation, Message
from app.models.feedback import Feedback

settings = get_settings()

TEST_DATABASE_URL = settings.database_url

# Create a separate engine for tests
test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
test_session_factory = async_sessionmaker(
    test_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
)

@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def setup_database():
    """Create all tables before tests, drop them after."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest_asyncio.fixture(loop_scope="session")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a clean database session for each test."""
    # We use a nested transaction so we can rollback after the test
    async with test_engine.connect() as conn:
        await conn.begin()
        await conn.begin_nested()
        
        async_session = AsyncSession(
            conn, expire_on_commit=False, autoflush=False
        )
        
        @pytest.hookimpl
        def sqlalchemy_handle_error(e):
            pass # ignore errors from rolling back

        yield async_session
        
        await async_session.close()
        await conn.rollback()

@pytest_asyncio.fixture(loop_scope="session")
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Provide an httpx AsyncClient connected to the test app."""
    app = create_app()

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    # Initialize external services manually since ASGITransport doesn't trigger lifespan
    await init_redis()
    init_qdrant()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    await close_redis()
    close_qdrant()
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(loop_scope="session")
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user and return it."""
    user = User(
        id=uuid.uuid4(),
        email=f"test_{uuid.uuid4().hex[:8]}@example.com",
        hashed_password=hash_password("testpassword123"),
        role="user",
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture(loop_scope="session")
async def admin_user(db_session: AsyncSession) -> User:
    """Create an admin test user and return it."""
    user = User(
        id=uuid.uuid4(),
        email=f"admin_{uuid.uuid4().hex[:8]}@example.com",
        hashed_password=hash_password("adminpassword123"),
        role="admin",
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture(loop_scope="session")
async def auth_headers(test_user: User) -> Dict[str, str]:
    """Return Authorization headers with a valid access token for test_user."""
    token = create_access_token({"sub": str(test_user.id), "role": test_user.role})
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture(loop_scope="session")
async def admin_headers(admin_user: User) -> Dict[str, str]:
    """Return Authorization headers with a valid access token for admin_user."""
    token = create_access_token({"sub": str(admin_user.id), "role": admin_user.role})
    return {"Authorization": f"Bearer {token}"}
