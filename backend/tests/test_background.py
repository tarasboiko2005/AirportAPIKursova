import asyncio
import logging
import time
from contextlib import suppress

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from airport.api import main as api_main
from airport.api.background import expire_orders_forever, expire_overdue_once
from airport.config import get_settings
from tests.test_orders import book, create_flight_with_tickets, expire_in_database, seat_statuses

INTERVAL = 0.01  # seconds: short, so the tests stay fast


class FakeRound:
    """Stands in for one expiry round: records when it ran and plays a script of results."""

    def __init__(self, results: list[int | Exception] | None = None) -> None:
        self.times: list[float] = []
        self._results = list(results or [])

    async def __call__(self) -> int:
        self.times.append(time.monotonic())
        if self._results:
            result = self._results.pop(0)
            if isinstance(result, Exception):
                raise result
            return result
        return 0


async def wait_for_rounds(fake: FakeRound, count: int) -> None:
    async with asyncio.timeout(2):  # a broken loop must fail the test, not hang it
        while len(fake.times) < count:
            await asyncio.sleep(0.005)


async def stop(task: asyncio.Task[None]) -> None:
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


async def test_loop_waits_the_interval_before_every_round() -> None:
    fake = FakeRound()
    started = time.monotonic()
    task = asyncio.create_task(expire_orders_forever(INTERVAL, fake))

    await asyncio.sleep(0)  # let the task start: it must be sleeping, not running a round
    assert fake.times == []
    await wait_for_rounds(fake, 3)
    await stop(task)

    # sleep() never wakes early, so every gap is at least the interval (a little slack for the
    # clock's resolution).
    between = [b - a for a, b in zip(fake.times, fake.times[1:], strict=False)]
    gaps = [fake.times[0] - started, *between]
    assert all(gap >= INTERVAL * 0.9 for gap in gaps)


async def test_failed_round_is_logged_and_the_loop_keeps_going(
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake = FakeRound([RuntimeError("database restarted"), 2])
    caplog.set_level(logging.INFO, logger="airport.api.background")
    task = asyncio.create_task(expire_orders_forever(INTERVAL, fake))

    await wait_for_rounds(fake, 3)  # the round after the failure ran, and so did the next one
    await stop(task)

    failures = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert [r.getMessage() for r in failures] == ["Expiring overdue orders failed"]
    assert failures[0].exc_info is not None  # the traceback is kept for whoever reads the log
    assert "Expired 2 overdue orders" in caplog.text


async def test_quiet_rounds_write_nothing_to_the_log(caplog: pytest.LogCaptureFixture) -> None:
    fake = FakeRound()  # every round closes 0 orders
    caplog.set_level(logging.INFO, logger="airport.api.background")
    task = asyncio.create_task(expire_orders_forever(INTERVAL, fake))

    await wait_for_rounds(fake, 2)
    await stop(task)

    assert caplog.records == []


async def test_cancel_stops_the_loop() -> None:
    fake = FakeRound()
    task = asyncio.create_task(expire_orders_forever(INTERVAL, fake))
    await wait_for_rounds(fake, 2)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    rounds_at_stop = len(fake.times)

    await asyncio.sleep(INTERVAL * 5)
    assert task.cancelled()
    assert len(fake.times) == rounds_at_stop  # nothing runs after the cancel


async def test_cancel_in_the_middle_of_a_round_is_not_swallowed() -> None:
    saw_cancel = asyncio.Event()

    async def hanging_round() -> int:
        try:
            await asyncio.Event().wait()  # never finishes by itself
        except asyncio.CancelledError:
            saw_cancel.set()
            raise
        return 0

    task = asyncio.create_task(expire_orders_forever(INTERVAL, hanging_round))
    await asyncio.sleep(INTERVAL * 5)  # now it is inside the round

    task.cancel()
    # If the loop caught the cancel like an ordinary error it would carry on forever and this
    # would time out.
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 1)
    assert saw_cancel.is_set()


async def test_one_round_closes_overdue_orders_and_frees_their_seats(
    auth_client: AsyncClient, session: AsyncSession, session_maker: async_sessionmaker[AsyncSession]
) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()
    await expire_in_database(session, order["id"])

    assert await expire_overdue_once(session_maker) == 1

    seats = await seat_statuses(auth_client, tickets[0]["flight_id"])
    assert seats["1A"] == "available"
    assert await expire_overdue_once(session_maker) == 0  # nothing is left to close


async def test_app_starts_the_loop_with_the_configured_interval_and_stops_it(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}

    async def fake_loop(interval_seconds: float) -> None:
        seen["interval"] = interval_seconds
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            seen["cancelled"] = True
            raise

    monkeypatch.setattr(api_main, "expire_orders_forever", fake_loop)

    async with app.router.lifespan_context(app):
        await asyncio.sleep(0)  # let the background task start
        assert seen == {"interval": get_settings().order_expiry_check_seconds}
    await asyncio.sleep(0)  # shutdown cancelled the task; let it notice

    assert seen["cancelled"] is True
