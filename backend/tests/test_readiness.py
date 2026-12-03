import asyncio
import logging

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from airport.api.dependencies import get_readiness_service
from airport.application.readiness import ReadinessReport, ReadinessService
from airport.infrastructure import probes
from airport.infrastructure.db.models import RequestLogModel
from airport.infrastructure.probes import DatabaseProbe, RedisProbe
from tests.fakes import FakeRedis


class FakeProbe:
    def __init__(self, up: bool) -> None:
        self._up = up

    async def is_up(self) -> bool:
        return self._up


def use_probes(app: FastAPI, database: bool, redis: bool) -> None:
    service = ReadinessService(FakeProbe(database), FakeProbe(redis))
    app.dependency_overrides[get_readiness_service] = lambda: service


# --- the report -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("database", "redis", "status"),
    [(True, True, "ok"), (True, False, "degraded"), (False, True, "down"), (False, False, "down")],
)
def test_status_follows_the_two_dependencies(database: bool, redis: bool, status: str) -> None:
    assert ReadinessReport(database=database, redis=redis).status == status


async def test_service_asks_both_probes() -> None:
    report = await ReadinessService(FakeProbe(True), FakeProbe(False)).check()

    assert (report.database, report.redis) == (True, False)


# --- the endpoint -----------------------------------------------------------------------------


async def test_everything_up_is_ok(client: AsyncClient, app: FastAPI) -> None:
    use_probes(app, database=True, redis=True)

    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "redis": "ok"}


async def test_redis_down_is_degraded_but_still_200(client: AsyncClient, app: FastAPI) -> None:
    use_probes(app, database=True, redis=False)

    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "database": "ok", "redis": "down"}


async def test_database_down_is_503(client: AsyncClient, app: FastAPI) -> None:
    use_probes(app, database=False, redis=True)

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "down", "database": "down", "redis": "ok"}


async def test_both_down_is_503(client: AsyncClient, app: FastAPI) -> None:
    use_probes(app, database=False, redis=False)

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "down", "database": "down", "redis": "down"}


async def test_the_real_probes_work_against_the_test_services(client: AsyncClient) -> None:
    # No override here: the default test wiring (test database and a fake Redis).
    response = await client.get("/health/ready")

    assert response.json() == {"status": "ok", "database": "ok", "redis": "ok"}


async def test_it_is_public_and_not_limited_or_logged(
    client: AsyncClient, app: FastAPI, session: AsyncSession
) -> None:
    use_probes(app, database=True, redis=True)

    response = await client.get("/health/ready")  # no X-API-Key

    assert response.status_code == 200
    assert "X-RateLimit-Limit" not in response.headers
    assert "X-Request-ID" in response.headers  # the request id is for every answer
    assert await session.scalar(select(RequestLogModel)) is None


async def test_it_is_listed_in_the_openapi_map_without_a_key(client: AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    assert "/health/ready" in schema["paths"]
    assert "security" not in schema["paths"]["/health/ready"]["get"]


# --- the probes -------------------------------------------------------------------------------


async def test_database_probe_is_up_when_the_database_answers(
    session_maker: async_sessionmaker[AsyncSession],
) -> None:
    assert await DatabaseProbe(session_maker).is_up() is True


async def test_database_probe_is_down_when_the_database_fails(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken_sessions() -> object:
        raise ConnectionError("password authentication failed for user airport")

    caplog.set_level(logging.WARNING, logger="airport.infrastructure.probes")

    assert await DatabaseProbe(broken_sessions).is_up() is False  # type: ignore[arg-type]
    assert "Readiness: database check failed" in caplog.text  # the reason stays in the log


async def test_database_probe_gives_up_when_the_database_hangs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class HangingSession:
        async def __aenter__(self) -> "HangingSession":
            await asyncio.Event().wait()  # never answers
            return self

        async def __aexit__(self, *exc_info: object) -> bool:
            return False

    monkeypatch.setattr(probes, "PROBE_TIMEOUT_SECONDS", 0.05)

    assert await DatabaseProbe(HangingSession).is_up() is False  # type: ignore[arg-type]


async def test_redis_probe_is_up_when_redis_answers() -> None:
    assert await RedisProbe(FakeRedis()).is_up() is True  # type: ignore[arg-type]


async def test_redis_probe_is_down_when_redis_fails() -> None:
    redis = FakeRedis()
    redis.is_down = True

    assert await RedisProbe(redis).is_up() is False  # type: ignore[arg-type]


async def test_redis_probe_gives_up_when_redis_hangs(monkeypatch: pytest.MonkeyPatch) -> None:
    class HangingRedis:
        async def ping(self) -> bool:
            await asyncio.Event().wait()
            return True

    monkeypatch.setattr(probes, "PROBE_TIMEOUT_SECONDS", 0.05)

    assert await RedisProbe(HangingRedis()).is_up() is False  # type: ignore[arg-type]


async def test_the_public_answer_never_contains_the_reason(
    client: AsyncClient, app: FastAPI
) -> None:
    def broken_sessions() -> object:
        raise ConnectionError("password authentication failed for user airport")

    service = ReadinessService(DatabaseProbe(broken_sessions), FakeProbe(True))  # type: ignore[arg-type]
    app.dependency_overrides[get_readiness_service] = lambda: service

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert "password" not in response.text
    assert "airport" not in response.text
