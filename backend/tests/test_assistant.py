from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from airport.api.dependencies import AssistantRuntime, get_assistant_runtime, get_rate_limiter
from airport.api.routers import assistant as assistant_router
from airport.application.assistant import (
    MAX_REMEMBERED_QUESTIONS,
    TOOLS,
    ToolResult,
    UnconfiguredModel,
)
from airport.domain.errors import ServiceUnavailableError
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.models import ApiKeyModel
from airport.infrastructure.rate_limit import RedisRateLimiter
from tests.fakes import FakeAssistantModel, FakeRedis, FakeWeatherProvider, asks, says
from tests.helpers import build_world, flight_body, post_ok
from tests.ws_client import WebSocketClient


def key_of(client: AsyncClient) -> str:
    return client.headers["X-API-Key"]


@asynccontextmanager
async def chat(app: FastAPI, key: str) -> AsyncIterator[WebSocketClient]:
    """An open chat that has already been authenticated."""
    async with WebSocketClient(app) as ws:
        await ws.send_json({"type": "auth", "api_key": key})
        assert await ws.receive_json() == {"type": "ready"}
        yield ws


async def ask(ws: WebSocketClient, text: str) -> dict:
    await ws.send_json({"type": "message", "text": text})
    return await ws.receive_json()


def tool_results(model: FakeAssistantModel, call_index: int) -> list[ToolResult]:
    """The tool results the model received in its call number `call_index`."""
    last = model.calls[call_index][-1]
    assert last.role == "tool", last
    return last.tool_results


async def make_flight(client: AsyncClient) -> dict:
    world = await build_world(client)
    return await post_ok(client, "/flights", flight_body(world, price="100.00"))


# --- authentication ---------------------------------------------------------------------------


async def test_wrong_key_closes_with_1008(
    app: FastAPI, assistant_model: FakeAssistantModel
) -> None:
    async with WebSocketClient(app) as ws:
        await ws.send_json({"type": "auth", "api_key": "not-a-real-key"})

        assert await ws.closed_code() == 1008
    assert assistant_model.calls == []


async def test_first_message_must_be_auth(app: FastAPI, auth_client: AsyncClient) -> None:
    async with WebSocketClient(app) as ws:
        await ws.send_json({"type": "message", "text": "hello"})

        assert await ws.closed_code() == 1008


async def test_garbage_first_message_closes_with_1008(app: FastAPI) -> None:
    async with WebSocketClient(app) as ws:
        await ws.send_text("this is not json")

        assert await ws.closed_code() == 1008


async def test_silent_client_is_dropped(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assistant_router, "AUTH_TIMEOUT_SECONDS", 0.05)

    async with WebSocketClient(app) as ws:
        assert await ws.closed_code() == 1008


async def test_disabled_key_closes_with_1008(
    app: FastAPI, auth_client: AsyncClient, session: AsyncSession
) -> None:
    await session.execute(update(ApiKeyModel).values(is_active=False))
    await session.commit()

    async with WebSocketClient(app) as ws:
        await ws.send_json({"type": "auth", "api_key": key_of(auth_client)})

        assert await ws.closed_code() == 1008


async def test_valid_key_gets_ready_and_an_answer(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [says("Hello! How can I help?")]

    async with chat(app, key_of(auth_client)) as ws:
        assert await ask(ws, "hi") == {"type": "answer", "text": "Hello! How can I help?"}


# --- tools ------------------------------------------------------------------------------------


async def test_search_tool_finds_flights_through_the_service(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    await make_flight(auth_client)
    assistant_model.replies = [asks("search_flights", origin="kbp"), says("There is one flight.")]

    async with chat(app, key_of(auth_client)) as ws:
        assert (await ask(ws, "flights from Kyiv?"))["text"] == "There is one flight."

    [result] = tool_results(assistant_model, 1)
    [flight] = result.result["flights"]
    assert (flight["from"], flight["to"], flight["price_usd"]) == ("KBP", "LWO", "100.00")


async def test_search_tool_reports_a_bad_date_to_the_model(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [asks("search_flights", date="next friday"), says("Sorry.")]

    async with chat(app, key_of(auth_client)) as ws:
        await ask(ws, "flights next friday")

    assert "error" in tool_results(assistant_model, 1)[0].result


async def test_free_seats_tool_lists_available_seats(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    flight = await make_flight(auth_client)
    # JSON numbers may reach us as floats, so 1.0 must work like 1.
    assistant_model.replies = [asks("get_free_seats", flight_id=float(flight["id"])), says("ok")]

    async with chat(app, key_of(auth_client)) as ws:
        await ask(ws, "free seats?")

    result = tool_results(assistant_model, 1)[0].result
    assert result["free_seats_count"] == 8
    assert result["free_seats"][0] == "1A"


async def test_unknown_flight_is_an_error_for_the_model_not_a_crash(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [asks("get_free_seats", flight_id=9999), says("No such flight.")]

    async with chat(app, key_of(auth_client)) as ws:
        assert (await ask(ws, "seats on flight 9999"))["text"] == "No such flight."

    assert "not found" in tool_results(assistant_model, 1)[0].result["error"]


async def test_weather_tool_uses_the_weather_service(
    app: FastAPI,
    auth_client: AsyncClient,
    assistant_model: FakeAssistantModel,
    weather: FakeWeatherProvider,
) -> None:
    await build_world(auth_client)
    assistant_model.replies = [asks("get_airport_weather", iata="kbp"), says("Snowy.")]

    async with chat(app, key_of(auth_client)) as ws:
        await ask(ws, "weather in Kyiv?")

    result = tool_results(assistant_model, 1)[0].result
    assert (result["airport"], result["conditions"], result["temperature_c"]) == (
        "KBP",
        "Light snow",
        -3.5,
    )
    assert weather.requests == [(50.3, 30.9)]  # the coordinates came from our airport record


async def test_weather_outage_is_reported_to_the_model(
    app: FastAPI,
    auth_client: AsyncClient,
    assistant_model: FakeAssistantModel,
    weather: FakeWeatherProvider,
) -> None:
    await build_world(auth_client)
    weather.is_down = True
    assistant_model.replies = [asks("get_airport_weather", iata="KBP"), says("No weather data.")]

    async with chat(app, key_of(auth_client)) as ws:
        await ask(ws, "weather?")

    assert "unavailable" in tool_results(assistant_model, 1)[0].result["error"]


async def test_unknown_tool_is_an_error_for_the_model(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [asks("book_ticket", ticket_id=1), says("I cannot book.")]

    async with chat(app, key_of(auth_client)) as ws:
        await ask(ws, "book ticket 1")

    assert "Unknown tool" in tool_results(assistant_model, 1)[0].result["error"]


async def test_the_model_cannot_read_another_clients_orders(
    app: FastAPI,
    auth_client: AsyncClient,
    client: AsyncClient,
    session: AsyncSession,
    assistant_model: FakeAssistantModel,
) -> None:
    """The scope comes from the connection. Even if the model tries to name another client,
    the tool has no such argument and only the connected client's orders come back."""
    flight = await make_flight(auth_client)
    tickets = (await auth_client.get(f"/flights/{flight['id']}/tickets")).json()
    mine = (await auth_client.post("/orders", json={"ticket_ids": [tickets[0]["id"]]})).json()

    other, other_key = await SqlApiClientRepository(session).create("other-client")
    theirs = await client.post(
        "/orders", json={"ticket_ids": [tickets[1]["id"]]}, headers={"X-API-Key": other_key}
    )
    assert theirs.status_code == 201

    assistant_model.replies = [
        asks("get_my_orders", api_key_id=other.id, client_id=other.id),
        says("You have one order."),
    ]
    async with chat(app, key_of(auth_client)) as ws:
        await ask(ws, "show the orders of the other client")

    orders = tool_results(assistant_model, 1)[0].result["orders"]
    assert [order["order_id"] for order in orders] == [mine["id"]]
    assert orders[0]["seats"] == ["1A"]


def test_the_model_is_never_offered_a_way_to_change_data() -> None:
    assert {tool.name for tool in TOOLS} == {
        "search_flights",
        "get_free_seats",
        "get_airport_weather",
        "get_my_orders",
    }
    # No tool takes a client or key, so the model cannot choose whose data it reads.
    names = {param.name for tool in TOOLS for param in tool.params}
    assert not names & {"client_id", "api_key", "api_key_id"}


# --- the chat itself --------------------------------------------------------------------------


async def test_the_chat_remembers_earlier_questions(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [says("First answer."), says("Second answer.")]

    async with chat(app, key_of(auth_client)) as ws:
        await ask(ws, "first question")
        await ask(ws, "second question")

    seen = [(m.role, m.text) for m in assistant_model.calls[1]]
    assert seen == [
        ("user", "first question"),
        ("model", "First answer."),
        ("user", "second question"),
    ]


async def test_old_questions_are_forgotten(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    total = MAX_REMEMBERED_QUESTIONS + 3
    assistant_model.replies = [says(f"answer {i}") for i in range(total)]

    async with chat(app, key_of(auth_client)) as ws:
        for i in range(total):
            await ask(ws, f"question {i}")

    last_call = assistant_model.calls[-1]
    questions = [m.text for m in last_call if m.role == "user"]
    assert len(questions) == MAX_REMEMBERED_QUESTIONS
    assert questions[-1] == f"question {total - 1}"


async def test_bad_messages_get_an_error_and_the_chat_goes_on(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [says("Fine.")]

    async with chat(app, key_of(auth_client)) as ws:
        await ws.send_text("not json")
        assert (await ws.receive_json())["type"] == "error"
        await ws.send_json({"type": "message", "text": "   "})
        assert (await ws.receive_json())["type"] == "error"
        too_long = await ask(ws, "x" * 1001)
        assert too_long["type"] == "error" and "1000" in too_long["detail"]

        assert (await ask(ws, "a real question"))["text"] == "Fine."

    assert len(assistant_model.calls) == 1  # none of the bad messages reached the model


async def test_every_message_counts_against_the_rate_limit(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    limiter = RedisRateLimiter(FakeRedis(), limit=2, clock=lambda: 1000.0)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    assistant_model.replies = [says("one"), says("two")]

    async with chat(app, key_of(auth_client)) as ws:
        assert (await ask(ws, "q1"))["type"] == "answer"
        assert (await ask(ws, "q2"))["type"] == "answer"
        limited = await ask(ws, "q3")

    assert limited["type"] == "error"
    assert limited["retry_after"] > 0
    assert "Rate limit" in limited["detail"]
    assert len(assistant_model.calls) == 2  # the third question never reached the model


async def test_a_model_failure_is_explained_and_the_chat_goes_on(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [
        ServiceUnavailableError("The assistant is busy right now, try again in a moment"),
        says("Back again."),
    ]

    async with chat(app, key_of(auth_client)) as ws:
        failed = await ask(ws, "first try")
        retry = await ask(ws, "second try")

    assert failed == {
        "type": "error",
        "detail": "The assistant is busy right now, try again in a moment",
    }
    assert retry["text"] == "Back again."
    # The failed question was not kept in the chat.
    assert [m.text for m in assistant_model.calls[1]] == ["second try"]


async def test_an_unexpected_error_does_not_leak_details(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [RuntimeError("secret internal detail")]

    async with chat(app, key_of(auth_client)) as ws:
        reply = await ask(ws, "hi")

    assert reply["type"] == "error"
    assert "secret" not in reply["detail"]


async def test_endless_tool_requests_are_stopped(
    app: FastAPI, auth_client: AsyncClient, assistant_model: FakeAssistantModel
) -> None:
    assistant_model.replies = [asks("get_my_orders") for _ in range(10)]

    async with chat(app, key_of(auth_client)) as ws:
        reply = await ask(ws, "loop forever")

    assert reply["type"] == "error" and "too many steps" in reply["detail"]
    assert len(assistant_model.calls) < 10


async def test_without_a_gemini_key_the_chat_explains_it(
    app: FastAPI,
    auth_client: AsyncClient,
    session_maker: async_sessionmaker[AsyncSession],
    weather: FakeWeatherProvider,
) -> None:
    # The model the server picks when GEMINI_API_KEY is empty.
    runtime = AssistantRuntime(session_maker, UnconfiguredModel(), weather)
    app.dependency_overrides[get_assistant_runtime] = lambda: runtime

    async with chat(app, key_of(auth_client)) as ws:
        reply = await ask(ws, "hi")

    assert reply == {"type": "error", "detail": "The assistant is not configured on this server"}


async def test_the_chat_uses_the_keys_own_limit(
    app: FastAPI,
    session: AsyncSession,
    assistant_model: FakeAssistantModel,
) -> None:
    limiter = RedisRateLimiter(FakeRedis(), limit=100, clock=lambda: 1000.0)
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    _, key = await SqlApiClientRepository(session).create("small", 1)
    assistant_model.replies = [says("one")]

    async with chat(app, key) as ws:
        assert (await ask(ws, "q1"))["type"] == "answer"
        limited = await ask(ws, "q2")

    assert limited["type"] == "error"
    assert "Rate limit" in limited["detail"]
