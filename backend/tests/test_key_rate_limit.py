import argparse
import sys

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport import cli
from airport.domain.clients.entities import ApiClient
from airport.domain.errors import InvalidValueError
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.models import ApiKeyModel
from tests.test_rate_limit_api import limit_to


async def make_key(session: AsyncSession, name: str, limit: int | None) -> str:
    _, key = await SqlApiClientRepository(session).create(name, limit)
    return key


async def get_countries(client: AsyncClient, key: str):
    return await client.get("/countries", headers={"X-API-Key": key})


async def test_two_keys_with_different_limits(
    client: AsyncClient, app: FastAPI, session: AsyncSession
) -> None:
    limit_to(app, limit=100)  # the global default is far away from both own limits
    small = await make_key(session, "small", 1)
    large = await make_key(session, "large", 3)

    small_statuses = [(await get_countries(client, small)).status_code for _ in range(2)]
    large_statuses = [(await get_countries(client, large)).status_code for _ in range(4)]

    assert small_statuses == [200, 429]
    assert large_statuses == [200, 200, 200, 429]


async def test_headers_show_the_limit_that_was_applied(
    client: AsyncClient, app: FastAPI, session: AsyncSession
) -> None:
    limit_to(app, limit=100)
    key = await make_key(session, "small", 5)

    response = await get_countries(client, key)

    assert response.headers["X-RateLimit-Limit"] == "5"
    assert response.headers["X-RateLimit-Remaining"] == "4"


async def test_key_without_own_limit_uses_the_global_one(
    client: AsyncClient, app: FastAPI, session: AsyncSession
) -> None:
    limit_to(app, limit=2)
    key = await make_key(session, "plain", None)

    responses = [await get_countries(client, key) for _ in range(3)]

    assert [response.status_code for response in responses] == [200, 200, 429]
    assert responses[0].headers["X-RateLimit-Limit"] == "2"


async def test_own_limit_can_be_higher_than_the_global_one(
    client: AsyncClient, app: FastAPI, session: AsyncSession
) -> None:
    limit_to(app, limit=1)
    key = await make_key(session, "generous", 3)

    statuses = [(await get_countries(client, key)).status_code for _ in range(3)]

    assert statuses == [200, 200, 200]


async def test_own_limit_is_read_back_from_the_database(session: AsyncSession) -> None:
    repository = SqlApiClientRepository(session)
    created, key = await repository.create("limited", 7)

    found = await repository.find_by_key(key)

    assert created.rate_limit_per_minute == 7
    assert found == created


async def test_key_without_own_limit_stores_null(session: AsyncSession) -> None:
    await SqlApiClientRepository(session).create("plain")

    stored = await session.scalar(select(ApiKeyModel.rate_limit_per_minute))

    assert stored is None


@pytest.mark.parametrize("bad_limit", [0, -1, -100])
async def test_zero_and_negative_limits_are_rejected(session: AsyncSession, bad_limit: int) -> None:
    with pytest.raises(InvalidValueError):
        await SqlApiClientRepository(session).create("bad", bad_limit)

    assert await session.scalar(select(ApiKeyModel)) is None  # nothing was stored


def test_entity_accepts_one_request_per_minute_and_no_limit() -> None:
    assert ApiClient(id=1, name="a", rate_limit_per_minute=1).rate_limit_per_minute == 1
    assert ApiClient(id=1, name="a").rate_limit_per_minute is None


@pytest.mark.parametrize(("text", "value"), [("1", 1), ("60", 60)])
def test_cli_accepts_a_positive_whole_number(text: str, value: int) -> None:
    assert cli.positive_int(text) == value


@pytest.mark.parametrize("text", ["0", "-5", "abc", "1.5", ""])
def test_cli_rejects_everything_else(text: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        cli.positive_int(text)


def run_cli(monkeypatch: pytest.MonkeyPatch, *args: str) -> list[tuple[str, int | None]]:
    """Run `create-key` with the given arguments; return the calls to create_key it made."""
    calls: list[tuple[str, int | None]] = []

    async def fake_create_key(name: str, rate_limit_per_minute: int | None = None) -> None:
        calls.append((name, rate_limit_per_minute))

    monkeypatch.setattr(cli, "create_key", fake_create_key)
    monkeypatch.setattr(sys, "argv", ["airport.cli", "create-key", *args])
    cli.main()
    return calls


def test_cli_passes_the_rate_limit_option(monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_cli(monkeypatch, "web", "--rate-limit", "5") == [("web", 5)]


def test_cli_without_the_option_leaves_the_limit_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_cli(monkeypatch, "web") == [("web", None)]


@pytest.mark.parametrize("bad", ["0", "-3", "many"])
def test_cli_refuses_a_bad_limit_and_creates_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    calls: list[tuple[str, int | None]] = []
    with pytest.raises(SystemExit) as exit_info:
        calls = run_cli(monkeypatch, "web", "--rate-limit", bad)

    assert exit_info.value.code == 2
    assert calls == []
    assert "--rate-limit" in capsys.readouterr().err
