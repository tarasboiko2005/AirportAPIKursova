from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.api.dependencies import get_rate_limiter
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.models import ApiKeyModel, RequestLogModel
from airport.infrastructure.rate_limit import RedisRateLimiter
from airport.infrastructure.request_log import RequestLogWriter
from tests.fakes import FakeClock, FakeRedis


async def all_logs(session: AsyncSession) -> list[RequestLogModel]:
    session.expire_all()  # the middleware wrote through another session
    result = await session.scalars(select(RequestLogModel).order_by(RequestLogModel.id))
    return list(result)


async def test_request_is_logged_with_key_id_endpoint_status_and_time(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    before = datetime.now(UTC) - timedelta(seconds=5)

    await auth_client.get("/countries", params={"limit": 5})

    key_id = await session.scalar(select(ApiKeyModel.id))
    (log,) = await all_logs(session)
    assert log.api_key_id == key_id
    assert (log.method, log.path, log.status_code) == ("GET", "/countries", 200)
    assert log.duration_ms >= 0
    assert log.created_at.replace(tzinfo=UTC) >= before


async def test_query_string_is_not_logged(auth_client: AsyncClient, session: AsyncSession) -> None:
    await auth_client.get("/flights", params={"origin": "KBP", "date": "2027-01-01"})

    (log,) = await all_logs(session)
    assert log.path == "/flights"


async def test_the_key_itself_is_never_stored(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    key = auth_client.headers["X-API-Key"]

    await auth_client.get("/countries")
    await auth_client.get("/countries", headers={"X-API-Key": "a-wrong-key-value"})

    for log in await all_logs(session):
        stored = f"{log.method} {log.path} {log.api_key_id} {log.status_code}"
        assert key not in stored
        assert "a-wrong-key-value" not in stored


async def test_request_without_a_valid_key_is_logged_without_key_id(
    client: AsyncClient, session: AsyncSession
) -> None:
    await client.get("/countries")
    await client.get("/countries", headers={"X-API-Key": "wrong"})

    logs = await all_logs(session)
    assert [(log.api_key_id, log.status_code) for log in logs] == [(None, 401), (None, 401)]


async def test_unknown_route_and_error_status_are_logged(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    await auth_client.get("/no-such-page")
    await auth_client.get("/countries/999")

    logs = await all_logs(session)
    assert [(log.path, log.status_code) for log in logs] == [
        ("/no-such-page", 404),
        ("/countries/999", 404),
    ]


async def test_rate_limited_request_is_logged_as_429(
    auth_client: AsyncClient, app: FastAPI, session: AsyncSession
) -> None:
    limiter = RedisRateLimiter(FakeRedis(), limit=1, clock=FakeClock())
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    await auth_client.get("/countries")
    await auth_client.get("/countries")

    logs = await all_logs(session)
    assert [log.status_code for log in logs] == [200, 429]
    assert logs[1].api_key_id is not None


async def test_health_checks_are_not_logged(client: AsyncClient, session: AsyncSession) -> None:
    await client.get("/health")
    await client.get("/version")

    logs = await all_logs(session)
    assert [log.path for log in logs] == ["/version"]


async def test_each_client_is_logged_under_its_own_key_id(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    other, other_key = await SqlApiClientRepository(session).create("other-client")
    other_id = other.id  # read now: all_logs() expires the session's objects

    await auth_client.get("/countries")
    await auth_client.get("/countries", headers={"X-API-Key": other_key})

    logs = await all_logs(session)
    assert logs[0].api_key_id != logs[1].api_key_id
    assert logs[1].api_key_id == other_id


async def test_a_failing_log_write_does_not_break_the_response(
    auth_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken_write(*args: object, **kwargs: object) -> None:
        raise RuntimeError("log database is down")

    monkeypatch.setattr(RequestLogWriter, "write", broken_write)

    response = await auth_client.get("/countries")

    assert response.status_code == 200


async def test_the_route_template_is_logged_instead_of_the_concrete_id(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    await auth_client.get("/countries/7")
    await auth_client.get("/countries/8")

    first, second = await all_logs(session)
    assert first.path == "/countries/7"
    assert first.route == second.route == "/countries/{country_id}"


async def test_an_unknown_url_has_no_route(auth_client: AsyncClient, session: AsyncSession) -> None:
    await auth_client.get("/no-such-page")

    (log,) = await all_logs(session)
    assert log.status_code == 404
    assert log.route is None
