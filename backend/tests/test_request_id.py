import asyncio
import logging
import uuid

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.api.request_id import choose_request_id, configure_logging, current_request_id
from airport.infrastructure.db.models import RequestLogModel
from airport.infrastructure.request_log import RequestLogWriter
from tests.fakes import FakeWeatherProvider
from tests.helpers import FRONTEND_ORIGIN
from tests.test_rate_limit_api import limit_to
from tests.test_weather import create_airport

HEADER = "X-Request-ID"


async def stored_logs(session: AsyncSession) -> list[RequestLogModel]:
    session.expire_all()  # the middleware wrote through another session
    return list(await session.scalars(select(RequestLogModel).order_by(RequestLogModel.id)))


# --- choosing the id --------------------------------------------------------------------------


async def test_a_new_uuid_is_made_when_the_client_sends_none(client: AsyncClient) -> None:
    response = await client.get("/version")

    assert str(uuid.UUID(response.headers[HEADER], version=4)) == response.headers[HEADER]


async def test_every_request_gets_a_different_id(client: AsyncClient) -> None:
    first = await client.get("/version")
    second = await client.get("/version")

    assert first.headers[HEADER] != second.headers[HEADER]


async def test_a_good_client_id_is_returned_unchanged(client: AsyncClient) -> None:
    response = await client.get("/version", headers={HEADER: "order-42_try-1"})

    assert response.headers[HEADER] == "order-42_try-1"


@pytest.mark.parametrize("good", ["a", "x" * 64, "ABC-xyz_019"])
def test_ids_of_allowed_shape_are_kept(good: str) -> None:
    assert choose_request_id(good) == good


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "x" * 65,
        "has space",
        "a/b",
        "semi;colon",
        "<script>",
        "dot.dot",
        "new\nline",
        "ідентифікатор",
    ],
)
def test_ids_of_any_other_shape_are_replaced(bad: str) -> None:
    chosen = choose_request_id(bad)

    assert chosen != bad
    uuid.UUID(chosen, version=4)  # a fresh random id


def test_no_header_means_a_new_id() -> None:
    uuid.UUID(choose_request_id(None), version=4)


async def test_a_bad_client_id_gets_a_fresh_one_in_the_answer(client: AsyncClient) -> None:
    response = await client.get("/version", headers={HEADER: "x" * 65})

    assert response.status_code == 200
    assert response.headers[HEADER] != "x" * 65
    uuid.UUID(response.headers[HEADER], version=4)


# --- the header on every kind of answer -------------------------------------------------------


async def test_service_endpoints_have_it(client: AsyncClient) -> None:
    for path in ("/health", "/version", "/openapi.json"):
        assert HEADER in (await client.get(path)).headers, path


async def test_it_is_on_401_404_and_422(client: AsyncClient, auth_client: AsyncClient) -> None:
    unauthorized = await client.get("/countries", headers={"X-API-Key": "wrong"})
    not_found = await auth_client.get("/countries/999999")
    invalid = await auth_client.get("/countries", params={"limit": 0})

    assert [r.status_code for r in (unauthorized, not_found, invalid)] == [401, 404, 422]
    for response in (unauthorized, not_found, invalid):
        assert HEADER in response.headers


async def test_it_is_on_429(auth_client: AsyncClient, app: FastAPI) -> None:
    limit_to(app, limit=1)
    await auth_client.get("/countries")

    blocked = await auth_client.get("/countries", headers={HEADER: "mine-1"})

    assert blocked.status_code == 429
    assert blocked.headers[HEADER] == "mine-1"


async def test_it_is_on_503(auth_client: AsyncClient, weather: FakeWeatherProvider) -> None:
    await create_airport(auth_client)
    weather.is_down = True

    response = await auth_client.get("/airports/KBP/weather")

    assert response.status_code == 503
    assert HEADER in response.headers


async def test_an_unexpected_error_is_a_clean_500_with_the_id(
    app: FastAPI, auth_client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("a bug")

    caplog.set_level(logging.ERROR, logger="airport.api.middleware")

    response = await auth_client.get("/boom", headers={HEADER: "crash-1"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}  # no details for the client
    assert response.headers[HEADER] == "crash-1"
    (record,) = caplog.records
    assert record.exc_info is not None  # the traceback is kept in the log
    assert record.request_id == "crash-1"  # type: ignore[attr-defined]


# --- CORS -------------------------------------------------------------------------------------


async def test_browsers_may_read_and_send_the_header(client: AsyncClient) -> None:
    answer = await client.get("/version", headers={"Origin": FRONTEND_ORIGIN})
    preflight = await client.options(
        "/orders",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-api-key,x-request-id",
        },
    )

    assert "x-request-id" in answer.headers["access-control-expose-headers"].lower()
    assert preflight.status_code == 200
    assert "x-request-id" in preflight.headers["access-control-allow-headers"].lower()


# --- the database log -------------------------------------------------------------------------


async def test_the_log_row_has_the_id_the_client_got(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    generated = await auth_client.get("/countries")
    await auth_client.get("/countries", headers={HEADER: "mine-2"})

    first, second = await stored_logs(session)
    assert first.request_id == generated.headers[HEADER]
    assert second.request_id == "mine-2"


async def test_a_refused_request_is_logged_with_its_id_too(
    client: AsyncClient, session: AsyncSession
) -> None:
    response = await client.get("/countries")

    (log,) = await stored_logs(session)
    assert log.status_code == 401
    assert log.request_id == response.headers[HEADER]


async def test_ids_of_parallel_requests_do_not_get_mixed(
    app: FastAPI, auth_client: AsyncClient
) -> None:
    ids = [f"req-{number}" for number in range(15)]
    paths = [f"/countries/{number}" for number in range(15)]

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-API-Key": auth_client.headers["X-API-Key"]},
    ) as parallel:
        answers = await asyncio.gather(
            *(
                parallel.get(path, headers={HEADER: rid})
                for rid, path in zip(ids, paths, strict=True)
            )
        )

    # Every answer carries the id of its own request, none of the 15 got another one's.
    assert [a.headers[HEADER] for a in answers] == ids


# --- the id in application log lines ----------------------------------------------------------


async def test_log_lines_written_during_a_request_carry_its_id(
    auth_client: AsyncClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    configure_logging()  # installs the record factory, as the real app does at start

    async def broken_write(*args: object, **kwargs: object) -> None:
        raise RuntimeError("log database is down")

    monkeypatch.setattr(RequestLogWriter, "write", broken_write)
    caplog.set_level(logging.ERROR, logger="airport.api.middleware")

    await auth_client.get("/countries", headers={HEADER: "trace-me"})

    ours = [r for r in caplog.records if r.getMessage() == "Could not write the request log"]
    assert [r.request_id for r in ours] == ["trace-me"]  # type: ignore[attr-defined]


def test_log_lines_outside_a_request_show_a_dash(caplog: pytest.LogCaptureFixture) -> None:
    configure_logging()

    with caplog.at_level(logging.INFO, logger="airport.test"):
        logging.getLogger("airport.test").info("startup")

    assert caplog.records[0].request_id == "-"  # type: ignore[attr-defined]


async def test_the_id_is_forgotten_after_the_request(client: AsyncClient) -> None:
    await client.get("/version", headers={HEADER: "short-lived"})

    assert current_request_id.get() is None
