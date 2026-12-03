from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from airport.api.dependencies import (
    AssistantRuntime,
    get_assistant_runtime,
    get_payment_gateway,
    get_rate_limiter,
    get_readiness_service,
    get_session,
    get_weather_provider,
)
from airport.api.main import create_app
from airport.application.readiness import ReadinessService
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.base import Base
from airport.infrastructure.probes import DatabaseProbe, RedisProbe
from airport.infrastructure.rate_limit import RedisRateLimiter
from tests.fakes import FakeAssistantModel, FakeGateway, FakeRedis, FakeWeatherProvider
from tests.helpers import FRONTEND_ORIGIN


@pytest.fixture
async def session_maker() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # In-memory SQLite keeps tests fast; StaticPool shares one connection so the data survives.
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)

    # SQLite ignores foreign keys by default, but Postgres enforces them, so tests must too.
    @event.listens_for(engine.sync_engine, "connect")
    def enable_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def session(session_maker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    """A session for the test itself (preparing or inspecting data directly)."""
    async with session_maker() as db_session:
        yield db_session


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def weather() -> FakeWeatherProvider:
    return FakeWeatherProvider()


@pytest.fixture
def assistant_model() -> FakeAssistantModel:
    return FakeAssistantModel()


@pytest.fixture
def app(
    session_maker: async_sessionmaker[AsyncSession],
    gateway: FakeGateway,
    weather: FakeWeatherProvider,
    assistant_model: FakeAssistantModel,
) -> FastAPI:
    test_app = create_app(log_session_factory=session_maker, cors_origins=[FRONTEND_ORIGIN])
    # Always replace Stripe and Open-Meteo: tests must never reach the network.
    test_app.dependency_overrides[get_payment_gateway] = lambda: gateway
    test_app.dependency_overrides[get_weather_provider] = lambda: weather
    # The chat gets the fake model and the test database, never Gemini.
    runtime = AssistantRuntime(session_maker, assistant_model, weather)
    test_app.dependency_overrides[get_assistant_runtime] = lambda: runtime
    # No real Redis in tests. The limit is huge so ordinary tests never meet it; the tests that
    # check 429 install their own limiter with a small limit.
    generous_limiter = RedisRateLimiter(FakeRedis(), limit=1_000_000)
    test_app.dependency_overrides[get_rate_limiter] = lambda: generous_limiter

    # The readiness check looks at the test database and a fake Redis, never at real services.
    readiness = ReadinessService(DatabaseProbe(session_maker), RedisProbe(FakeRedis()))
    test_app.dependency_overrides[get_readiness_service] = lambda: readiness

    async def override_session() -> AsyncIterator[AsyncSession]:
        # A new session per request, as in production: no state is shared between requests.
        async with session_maker() as request_session:
            yield request_session

    test_app.dependency_overrides[get_session] = override_session
    return test_app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client:
        yield test_client


@pytest.fixture
async def auth_client(client: AsyncClient, session: AsyncSession) -> AsyncClient:
    """A client that already sends a valid X-API-Key header."""
    _, key = await SqlApiClientRepository(session).create("test-client")
    client.headers["X-API-Key"] = key
    return client
