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


RATE_HEADERS = ("X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset")


async def test_answers_of_limited_endpoints_carry_the_rate_limit_headers(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=3)

    response = await auth_client.get("/countries")

    assert response.status_code == 200
    assert response.headers["X-RateLimit-Limit"] == "3"
    assert response.headers["X-RateLimit-Remaining"] == "2"
    # The fake clock stands 15 s into the minute, as in the Retry-After test above.
    assert response.headers["X-RateLimit-Reset"] == "45"


async def test_remaining_goes_down_with_every_request(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=3)

    remaining = [
        (await auth_client.get("/countries")).headers["X-RateLimit-Remaining"] for _ in range(3)
    ]

    assert remaining == ["2", "1", "0"]


async def test_remaining_is_zero_on_429_and_matches_retry_after(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=2)
    await auth_client.get("/countries")
    await auth_client.get("/countries")

    blocked = await auth_client.get("/countries")

    assert blocked.status_code == 429
    assert blocked.headers["X-RateLimit-Limit"] == "2"
    assert blocked.headers["X-RateLimit-Remaining"] == "0"
    assert blocked.headers["X-RateLimit-Reset"] == blocked.headers["Retry-After"] == "45"


async def test_headers_start_over_in_the_next_minute(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    clock = FakeClock()
    limit_to(app, limit=2, clock=clock)
    await auth_client.get("/countries")
    await auth_client.get("/countries")

    clock.now += 45  # the next minute begins
    fresh = await auth_client.get("/countries")

    assert fresh.headers["X-RateLimit-Remaining"] == "1"
    assert fresh.headers["X-RateLimit-Reset"] == "60"


async def test_error_answers_of_limited_endpoints_carry_the_headers_too(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=5)

    not_found = await auth_client.get("/countries/999")
    invalid = await auth_client.get("/countries", params={"limit": 0})

    assert (not_found.status_code, invalid.status_code) == (404, 422)
    assert not_found.headers["X-RateLimit-Remaining"] == "4"
    assert invalid.headers["X-RateLimit-Remaining"] == "3"


async def test_answer_for_a_wrong_key_has_no_rate_limit_headers(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=5)

    response = await auth_client.get("/countries", headers={"X-API-Key": "wrong"})

    assert response.status_code == 401
    assert not any(name in response.headers for name in RATE_HEADERS)


async def test_answer_without_a_key_has_no_rate_limit_headers(
    client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=5)

    response = await client.get("/countries")

    assert response.status_code == 401
    assert not any(name in response.headers for name in RATE_HEADERS)


async def test_service_endpoints_have_no_rate_limit_headers(
    client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=5)

    for path in ("/health", "/version", "/docs", "/openapi.json"):
        response = await client.get(path)
        assert response.status_code == 200, path
        assert not any(name in response.headers for name in RATE_HEADERS), path


async def test_headers_are_left_out_when_redis_is_down(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    redis = FakeRedis()
    redis.is_down = True
    limit_to(app, limit=1, redis=redis)

    response = await auth_client.get("/countries")

    assert response.status_code == 200
    assert not any(name in response.headers for name in RATE_HEADERS)
