import json
import logging

import httpx
import pytest

from airport.application.assistant import TOOLS, Message, ToolCall, ToolResult
from airport.domain.errors import ServiceUnavailableError
from airport.infrastructure.gemini import GeminiModel

KEY = "AQ.test-key-that-must-never-leak"


def model_with(handler: httpx.MockTransport) -> GeminiModel:
    return GeminiModel(KEY, "gemini-test", client=httpx.AsyncClient(transport=handler))


def answering(payload: dict, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status, json=payload))


def text_reply(text: str) -> dict:
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}}]}


async def test_request_goes_to_the_model_with_the_key_in_a_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=text_reply("Hi"))

    await model_with(httpx.MockTransport(handler)).generate(
        "be brief", [Message(role="user", text="hello")], TOOLS
    )

    [request] = seen
    assert request.url.path.endswith("/models/gemini-test:generateContent")
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)  # addresses end up in logs


async def test_request_body_carries_prompt_tools_and_history() -> None:
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=text_reply("Done"))

    stored_model_turn = {"role": "model", "parts": [{"functionCall": {"name": "get_my_orders"}}]}
    history = [
        Message(role="user", text="my orders?"),
        Message(
            role="model",
            tool_calls=[ToolCall("get_my_orders", {})],
            provider_data=stored_model_turn,
        ),
        Message(role="tool", tool_results=[ToolResult("get_my_orders", {"orders": []})]),
    ]
    await model_with(httpx.MockTransport(handler)).generate("be brief", history, TOOLS)

    [body] = bodies
    assert body["systemInstruction"] == {"parts": [{"text": "be brief"}]}
    assert body["contents"][0] == {"role": "user", "parts": [{"text": "my orders?"}]}
    # The model's own turn goes back exactly as Gemini sent it (thought signatures and all).
    assert body["contents"][1] == stored_model_turn
    assert body["contents"][2] == {
        "role": "user",
        "parts": [{"functionResponse": {"name": "get_my_orders", "response": {"orders": []}}}],
    }
    declarations = {d["name"]: d for d in body["tools"][0]["functionDeclarations"]}
    assert set(declarations) == {t.name for t in TOOLS}
    seats = declarations["get_free_seats"]["parameters"]
    assert seats["type"] == "OBJECT"
    assert seats["properties"]["flight_id"]["type"] == "INTEGER"
    assert seats["required"] == ["flight_id"]
    assert "parameters" not in declarations["get_my_orders"]  # a tool without arguments


async def test_text_answer_is_parsed() -> None:
    reply = await model_with(answering(text_reply("Hello there"))).generate(
        "p", [Message(role="user", text="hi")], TOOLS
    )

    assert (reply.role, reply.text, reply.tool_calls) == ("model", "Hello there", [])


async def test_tool_request_is_parsed() -> None:
    payload = {
        "candidates": [
            {
                "content": {
                    "role": "model",
                    "parts": [
                        {"functionCall": {"name": "search_flights", "args": {"origin": "KBP"}}}
                    ],
                }
            }
        ]
    }

    reply = await model_with(answering(payload)).generate(
        "p", [Message(role="user", text="flights")], TOOLS
    )

    assert reply.tool_calls == [ToolCall("search_flights", {"origin": "KBP"})]
    assert reply.provider_data == payload["candidates"][0]["content"]


async def test_thinking_parts_are_not_shown_to_the_customer() -> None:
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [{"text": "internal reasoning", "thought": True}, {"text": "Answer"}]
                }
            }
        ]
    }

    reply = await model_with(answering(payload)).generate(
        "p", [Message(role="user", text="hi")], TOOLS
    )

    assert reply.text == "Answer"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (429, "busy"),
        (500, "temporarily unavailable"),
        (503, "temporarily unavailable"),
        (400, "not available"),
        (403, "not available"),
    ],
)
async def test_http_errors_become_clear_messages(status: int, expected: str) -> None:
    transport = answering({"error": {"message": f"details with {KEY}"}}, status)

    with pytest.raises(ServiceUnavailableError) as raised:
        await model_with(transport).generate("p", [Message(role="user", text="hi")], TOOLS)

    assert expected in str(raised.value)
    assert KEY not in str(raised.value)
    assert "details" not in str(raised.value)  # Google's text is for the log, not the customer


async def test_unexpected_status_is_logged_for_the_operator(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR), pytest.raises(ServiceUnavailableError):
        await model_with(answering({"error": {"message": "API key not valid"}}, 400)).generate(
            "p", [Message(role="user", text="hi")], TOOLS
        )

    assert "API key not valid" in caplog.text


async def test_network_failure_becomes_a_clear_message() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot connect to {request.url} with {KEY}")

    with pytest.raises(ServiceUnavailableError) as raised:
        await model_with(httpx.MockTransport(handler)).generate(
            "p", [Message(role="user", text="hi")], TOOLS
        )

    assert "not responding" in str(raised.value)
    assert KEY not in str(raised.value)
    assert raised.value.__cause__ is None  # the original error text is not chained along


async def test_timeout_becomes_a_clear_message() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow")

    with pytest.raises(ServiceUnavailableError, match="not responding"):
        await model_with(httpx.MockTransport(handler)).generate(
            "p", [Message(role="user", text="hi")], TOOLS
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"promptFeedback": {"blockReason": "SAFETY"}},  # question blocked, no candidates
        {"candidates": [{"finishReason": "SAFETY"}]},  # answer blocked, no content
        {"candidates": [{"content": {"parts": []}}]},
    ],
)
async def test_blocked_or_empty_answers_are_explained(payload: dict) -> None:
    with pytest.raises(ServiceUnavailableError, match="cannot answer"):
        await model_with(answering(payload)).generate("p", [Message(role="user", text="hi")], TOOLS)
