"""A tiny WebSocket client for tests.

It talks to the ASGI app directly, in the same event loop as the test, so the test database
(a single in-memory SQLite connection) can be shared without threads.
"""

import asyncio
import json
from typing import Any

from fastapi import FastAPI

TIMEOUT = 5  # seconds: a broken test should fail, not hang


class WebSocketClient:
    def __init__(self, app: FastAPI, path: str = "/ws/assistant") -> None:
        self._app = app
        self._path = path
        self._to_app: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._from_app: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "WebSocketClient":
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "path": self._path,
            "raw_path": self._path.encode(),
            "query_string": b"",
            "root_path": "",
            "headers": [],
            "client": ("test", 1),
            "server": ("test", 80),
            "subprotocols": [],
        }
        self._task = asyncio.create_task(self._app(scope, self._to_app.get, self._from_app.put))
        await self._to_app.put({"type": "websocket.connect"})
        accepted = await self._next()
        assert accepted["type"] == "websocket.accept", accepted
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._to_app.put({"type": "websocket.disconnect", "code": 1000})
        assert self._task is not None
        try:
            await asyncio.wait_for(self._task, TIMEOUT)
        except TimeoutError:
            self._task.cancel()

    async def _next(self) -> dict[str, Any]:
        return await asyncio.wait_for(self._from_app.get(), TIMEOUT)

    async def send_json(self, data: object) -> None:
        await self.send_text(json.dumps(data))

    async def send_text(self, text: str) -> None:
        await self._to_app.put({"type": "websocket.receive", "text": text})

    async def receive_json(self) -> dict[str, Any]:
        message = await self._next()
        assert message["type"] == "websocket.send", message
        return json.loads(message["text"])

    async def closed_code(self) -> int:
        """Wait for the server to close the connection and return its close code."""
        message = await self._next()
        assert message["type"] == "websocket.close", message
        return message["code"]
