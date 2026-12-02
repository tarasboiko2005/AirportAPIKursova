from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from airport.api.dependencies import get_session
from airport.api.main import create_app
from airport.infrastructure.api_keys import create_api_key
from airport.infrastructure.db.base import Base


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    # In-memory SQLite keeps tests fast; StaticPool shares one connection so the data survives.
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)

    # SQLite ignores foreign keys by default, but Postgres enforces them, so tests must too.
    @event.listens_for(engine.sync_engine, "connect")
    def enable_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as db_session:
        yield db_session
    await engine.dispose()


@pytest.fixture
def app(session: AsyncSession) -> FastAPI:
    test_app = create_app()

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    test_app.dependency_overrides[get_session] = override_session
    return test_app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client:
        yield test_client


@pytest.fixture
async def auth_client(client: AsyncClient, session: AsyncSession) -> AsyncClient:
    """A client that already sends a valid X-API-Key header."""
    _, key = await create_api_key(session, "test-client")
    client.headers["X-API-Key"] = key
    return client
