from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from airport.api.dependencies import get_rate_limiter
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.rate_limit import RedisRateLimiter
from tests.fakes import FakeClock, FakeRedis


def limit_to(
    app: FastAPI, limit: int, redis: FakeRedis | None = None, clock: FakeClock | None = None
) -> None:
    limiter = RedisRateLimiter(redis or FakeRedis(), limit=limit, clock=clock or FakeClock())
    app.dependency_overrides[get_rate_limiter] = lambda: limiter


async def test_request_over_the_limit_gets_429_with_retry_after(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=3)

    statuses = [(await auth_client.get("/countries")).status_code for _ in range(3)]
    blocked = await auth_client.get("/countries")

    assert statuses == [200, 200, 200]
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Rate limit exceeded"}
    assert blocked.headers["Retry-After"] == "45"


async def test_limit_is_counted_for_each_key_separately(
    auth_client: AsyncClient, app: FastAPI, session: AsyncSession
) -> None:
    limit_to(app, limit=1)
    _, other_key = await SqlApiClientRepository(session).create("other-client")

    await auth_client.get("/countries")
    first_client_again = await auth_client.get("/countries")
    other_client = await auth_client.get("/countries", headers={"X-API-Key": other_key})

    assert first_client_again.status_code == 429
    assert other_client.status_code == 200


async def test_allowance_returns_in_the_next_minute(auth_client: AsyncClient, app: FastAPI) -> None:
    clock = FakeClock()
    limit_to(app, limit=1, clock=clock)
    await auth_client.get("/countries")
    assert (await auth_client.get("/countries")).status_code == 429

    clock.now += 45

    assert (await auth_client.get("/countries")).status_code == 200


async def test_wrong_key_requests_do_not_use_up_any_allowance(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=2)

    for _ in range(5):
        response = await auth_client.get("/countries", headers={"X-API-Key": "wrong"})
        assert response.status_code == 401

    assert (await auth_client.get("/countries")).status_code == 200


async def test_service_endpoints_are_not_limited(client: AsyncClient, app: FastAPI) -> None:
    limit_to(app, limit=1)

    for path in ("/health", "/version", "/health", "/docs"):
        assert (await client.get(path)).status_code == 200, path


async def test_api_keeps_working_when_redis_is_down(auth_client: AsyncClient, app: FastAPI) -> None:
    redis = FakeRedis()
    redis.is_down = True
    limit_to(app, limit=1, redis=redis)

    statuses = [(await auth_client.get("/countries")).status_code for _ in range(4)]

    assert statuses == [200, 200, 200, 200]
