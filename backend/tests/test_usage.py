from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.models import ApiKeyModel, RequestLogModel
from tests.test_rate_limit_api import limit_to


async def my_key_id(session: AsyncSession) -> int:
    return (await session.scalars(select(ApiKeyModel.id).order_by(ApiKeyModel.id))).first() or 0


async def add_log(
    session: AsyncSession,
    api_key_id: int | None,
    *,
    path: str = "/countries",
    route: str | None = "/countries",
    method: str = "GET",
    status: int = 200,
    duration_ms: float = 10.0,
    age: timedelta = timedelta(minutes=1),
) -> None:
    session.add(
        RequestLogModel(
            api_key_id=api_key_id,
            method=method,
            path=path,
            route=route,
            status_code=status,
            duration_ms=duration_ms,
            created_at=datetime.now(UTC) - age,
        )
    )
    await session.commit()


async def usage(client: AsyncClient) -> dict:
    response = await client.get("/usage")
    assert response.status_code == 200
    return response.json()


async def test_a_new_key_has_an_empty_report(auth_client: AsyncClient) -> None:
    report = await usage(auth_client)

    assert report["total_requests"] == 0
    assert report["by_status"] == {}
    assert report["top_endpoints"] == []
    assert report["average_duration_ms"] is None
    assert report["last_request_at"] is None


async def test_it_needs_an_api_key(client: AsyncClient) -> None:
    assert (await client.get("/usage")).status_code == 401
    assert (await client.get("/usage", headers={"X-API-Key": "wrong"})).status_code == 401


async def test_it_is_a_limited_endpoint_in_the_openapi_map(
    auth_client: AsyncClient, app: FastAPI
) -> None:
    limit_to(app, limit=5)

    response = await auth_client.get("/usage")
    schema = (await auth_client.get("/openapi.json")).json()

    assert response.headers["X-RateLimit-Limit"] == "5"
    assert schema["paths"]["/usage"]["get"]["security"] == [{"APIKeyHeader": []}]


async def test_it_counts_the_real_requests_of_the_key(auth_client: AsyncClient) -> None:
    for _ in range(3):
        await auth_client.get("/countries")
    await auth_client.get("/countries/999")

    report = await usage(auth_client)

    assert report["total_requests"] == 4
    assert report["by_status"] == {"200": 3, "404": 1}
    assert report["last_request_at"] is not None
    assert report["average_duration_ms"] > 0


async def test_the_usage_call_is_not_in_its_own_numbers_but_is_in_the_next(
    auth_client: AsyncClient,
) -> None:
    first = await usage(auth_client)
    second = await usage(auth_client)

    assert first["total_requests"] == 0
    assert second["total_requests"] == 1
    assert second["top_endpoints"] == [{"method": "GET", "endpoint": "/usage", "requests": 1}]


async def test_other_keys_requests_are_not_counted(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    mine = await my_key_id(session)
    other, other_key = await SqlApiClientRepository(session).create("other-client")
    for _ in range(5):
        await auth_client.get("/countries", headers={"X-API-Key": other_key})
    await add_log(session, other.id, status=500, path="/secret", route="/secret")
    await add_log(session, None, status=401)  # a request without a valid key belongs to nobody
    await add_log(session, mine, status=200)

    report = await usage(auth_client)

    assert report["total_requests"] == 1
    assert report["by_status"] == {"200": 1}
    assert [e["endpoint"] for e in report["top_endpoints"]] == ["/countries"]
    # And the other key sees only its own.
    other_report = (await auth_client.get("/usage", headers={"X-API-Key": other_key})).json()
    assert other_report["total_requests"] == 6
    assert "200" in other_report["by_status"]


async def test_only_the_last_24_hours_are_counted(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    mine = await my_key_id(session)
    await add_log(session, mine, age=timedelta(hours=23, minutes=59))
    await add_log(session, mine, age=timedelta(hours=24, minutes=1))
    await add_log(session, mine, age=timedelta(days=30))

    report = await usage(auth_client)

    assert report["total_requests"] == 1


async def test_last_request_time_looks_beyond_the_window(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    mine = await my_key_id(session)
    await add_log(session, mine, age=timedelta(days=3))

    report = await usage(auth_client)

    assert report["total_requests"] == 0
    assert report["average_duration_ms"] is None
    last = datetime.fromisoformat(report["last_request_at"])
    assert timedelta(days=2, hours=23) < datetime.now(UTC) - last < timedelta(days=3, hours=1)


async def test_status_codes_are_counted_separately(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    mine = await my_key_id(session)
    for status in (200, 200, 201, 404, 409, 429):
        await add_log(session, mine, status=status)

    report = await usage(auth_client)

    assert report["by_status"] == {"200": 2, "201": 1, "404": 1, "409": 1, "429": 1}
    assert report["total_requests"] == 6


async def test_average_duration(auth_client: AsyncClient, session: AsyncSession) -> None:
    mine = await my_key_id(session)
    for duration in (10.0, 20.0, 33.0):
        await add_log(session, mine, duration_ms=duration)

    assert (await usage(auth_client))["average_duration_ms"] == 21.0


async def test_requests_to_one_endpoint_are_grouped_by_route_template(
    auth_client: AsyncClient,
) -> None:
    for country_id in (1, 2, 3):
        await auth_client.get(f"/countries/{country_id}")
    await auth_client.get("/countries")

    report = await usage(auth_client)

    assert report["top_endpoints"] == [
        {"method": "GET", "endpoint": "/countries/{country_id}", "requests": 3},
        {"method": "GET", "endpoint": "/countries", "requests": 1},
    ]


async def test_top_endpoints_are_sorted_and_limited_to_five(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    mine = await my_key_id(session)
    for number, requests in enumerate([1, 7, 3, 5, 2, 6, 4]):
        for _ in range(requests):
            await add_log(session, mine, route=f"/e{number}", path=f"/e{number}")

    report = await usage(auth_client)

    assert [(e["endpoint"], e["requests"]) for e in report["top_endpoints"]] == [
        ("/e1", 7),
        ("/e5", 6),
        ("/e3", 5),
        ("/e6", 4),
        ("/e2", 3),
    ]
    assert report["total_requests"] == 28  # the total counts everything, not only the top five


async def test_the_method_is_part_of_the_endpoint(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    mine = await my_key_id(session)
    await add_log(session, mine, method="GET", route="/orders")
    await add_log(session, mine, method="POST", route="/orders")
    await add_log(session, mine, method="POST", route="/orders")

    report = await usage(auth_client)

    assert [(e["method"], e["requests"]) for e in report["top_endpoints"]] == [
        ("POST", 2),
        ("GET", 1),
    ]


async def test_old_rows_without_a_route_fall_back_to_the_path(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    mine = await my_key_id(session)
    await add_log(session, mine, route=None, path="/legacy/5")

    report = await usage(auth_client)

    assert report["top_endpoints"] == [{"method": "GET", "endpoint": "/legacy/5", "requests": 1}]
