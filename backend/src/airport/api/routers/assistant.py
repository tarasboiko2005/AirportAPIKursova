"""Chat WebSocket: /ws/assistant.

Messages are JSON in both directions.

Client -> server:  {"type": "auth", "api_key": "..."}   must be the first message
                   {"type": "message", "text": "..."}   a question
Server -> client:  {"type": "ready"}                    the key was accepted
                   {"type": "answer", "text": "..."}
                   {"type": "error", "detail": "...", "retry_after": 12}   retry_after only for 429

A wrong key closes the connection with code 1008 (policy violation). Other problems are
reported as "error" messages and the chat goes on.
"""

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from airport.api.dependencies import AssistantRuntime, AssistantRuntimeDep, RateLimiterDep
from airport.application.assistant import Message
from airport.domain.clients.entities import ApiClient
from airport.domain.errors import ServiceUnavailableError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["assistant"])

# A client that connects and says nothing must not hold the connection forever.
AUTH_TIMEOUT_SECONDS = 10
MAX_QUESTION_LENGTH = 1000


async def _receive_json(websocket: WebSocket) -> dict[str, Any] | None:
    """The next message as a dict, or None if it is not a JSON object. Raises on disconnect."""
    frame = await websocket.receive()
    if frame["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(frame.get("code", 1000))
    try:
        data = json.loads(frame.get("text") or "")
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


async def _send_error(websocket: WebSocket, detail: str, **extra: Any) -> None:
    await websocket.send_json({"type": "error", "detail": detail, **extra})


@router.websocket("/ws/assistant")
async def assistant_chat(
    websocket: WebSocket, runtime: AssistantRuntimeDep, limiter: RateLimiterDep
) -> None:
    # The connection must be accepted before it can be closed with our own code 1008;
    # closing a not yet accepted connection would be reported as a plain HTTP 403.
    await websocket.accept()
    try:
        client = await _authenticate(websocket, runtime)
        if client is None:
            return
        await websocket.send_json({"type": "ready"})

        history: list[Message] = []
        while True:
            data = await _receive_json(websocket)
            text = data.get("text") if data and data.get("type") == "message" else None
            if not isinstance(text, str) or not text.strip():
                await _send_error(websocket, 'Send {"type": "message", "text": "your question"}')
                continue
            if len(text) > MAX_QUESTION_LENGTH:
                await _send_error(
                    websocket, f"Questions are limited to {MAX_QUESTION_LENGTH} characters"
                )
                continue

            # Every question counts against the key's limit, like an HTTP request does.
            verdict = await limiter.hit(client.id, client.rate_limit_per_minute)
            if not verdict.allowed:
                await _send_error(
                    websocket,
                    f"Rate limit exceeded, try again in {verdict.retry_after} seconds",
                    retry_after=verdict.retry_after,
                )
                continue

            try:
                async with runtime.open_service() as service:
                    answer = await service.answer(client.id, history, text.strip())
            except ServiceUnavailableError as error:
                await _send_error(websocket, str(error))
                continue
            except Exception:
                # A bug in one answer must not drop the chat, and must not reach the customer.
                logger.exception("Assistant failed")
                await _send_error(websocket, "Something went wrong, please try again")
                continue
            await websocket.send_json({"type": "answer", "text": answer})
    except WebSocketDisconnect:
        return


async def _authenticate(websocket: WebSocket, runtime: AssistantRuntime) -> ApiClient | None:
    try:
        first = await asyncio.wait_for(_receive_json(websocket), AUTH_TIMEOUT_SECONDS)
    except TimeoutError:
        first = None

    key = first.get("api_key") if first and first.get("type") == "auth" else None
    client = await runtime.authenticate(key) if isinstance(key, str) and key else None
    if client is None:
        # The same reason for every failure, as for the HTTP 401.
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid API key")
    return client
