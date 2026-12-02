from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from airport.api.dependencies import ApiKeyDep, get_session
from airport.api.main import create_app
from airport.infrastructure.db.base import Base


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    # In-memory SQLite keeps tests fast; StaticPool shares one connection so the data survives.
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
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

    # A throwaway protected route: real protected routes arrive in later stages.
    @test_app.get("/_protected")
    async def protected(api_key: ApiKeyDep) -> dict[str, str]:
        return {"client": api_key.name}

    return test_app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client:
        yield test_client
