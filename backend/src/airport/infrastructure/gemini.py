import logging
from typing import Any

import httpx

from airport.application.assistant import Message, ToolCall, ToolSpec
from airport.domain.errors import ServiceUnavailableError

logger = logging.getLogger(__name__)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def _tool_declaration(tool: ToolSpec) -> dict[str, Any]:
    declaration: dict[str, Any] = {"name": tool.name, "description": tool.description}
    if tool.params:
        declaration["parameters"] = {
            "type": "OBJECT",
            "properties": {
                param.name: {"type": param.type.upper(), "description": param.description}
                for param in tool.params
            },
            "required": [param.name for param in tool.params if param.required],
        }
    return declaration


def _to_gemini(message: Message) -> dict[str, Any]:
    if message.role == "user":
        return {"role": "user", "parts": [{"text": message.text}]}
    if message.role == "tool":
        # Gemini expects tool results as a "user" turn made of functionResponse parts.
        parts = [
            {"functionResponse": {"name": result.name, "response": result.result}}
            for result in message.tool_results
        ]
        return {"role": "user", "parts": parts}
    if message.provider_data is not None:
        return message.provider_data  # exactly what Gemini sent, thought signatures included
    parts = [{"text": message.text}] if message.text else []
    parts += [{"functionCall": {"name": c.name, "args": c.args}} for c in message.tool_calls]
    return {"role": "model", "parts": parts}


class GeminiModel:
    """Talks to Google's Gemini API over plain HTTP, like the Stripe and Open-Meteo clients."""

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.AsyncClient | None = None,
        timeout: float = 20.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def generate(
        self, system_prompt: str, history: list[Message], tools: list[ToolSpec]
    ) -> Message:
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [_to_gemini(message) for message in history],
            "tools": [{"functionDeclarations": [_tool_declaration(tool) for tool in tools]}],
        }
        try:
            response = await self._client.post(
                f"{BASE_URL}/{self._model}:generateContent",
                json=body,
                # In a header, not in the address: addresses end up in logs and error messages.
                headers={"x-goog-api-key": self._api_key},
            )
        except httpx.HTTPError as error:
            # Only the exception class is logged: its text could contain request details.
            logger.warning("Gemini request failed: %s", type(error).__name__)
            raise ServiceUnavailableError(
                "The assistant is not responding, try again in a moment"
            ) from None

        if response.status_code == 429:
            raise ServiceUnavailableError("The assistant is busy right now, try again in a moment")
        if response.status_code >= 500:
            raise ServiceUnavailableError("The assistant is temporarily unavailable")
        if response.status_code != 200:
            # 400/403/404: a wrong key, model name or request. The reader of the log needs to see
            # it, the customer only needs to know it does not work.
            logger.error("Gemini answered %s: %s", response.status_code, response.text[:300])
            raise ServiceUnavailableError("The assistant is not available right now")
        return self._parse(response.json())

    @staticmethod
    def _parse(data: dict[str, Any]) -> Message:
        candidates = data.get("candidates") or []
        content = candidates[0].get("content") if candidates else None
        parts = (content or {}).get("parts") or []
        if not parts:
            # The question was blocked by Gemini's safety filter, or the answer came out empty.
            raise ServiceUnavailableError("The assistant cannot answer this question")

        text = "".join(
            part["text"] for part in parts if "text" in part and not part.get("thought")
        ).strip()
        calls = [
            ToolCall(part["functionCall"]["name"], dict(part["functionCall"].get("args") or {}))
            for part in parts
            if "functionCall" in part
        ]
        return Message(role="model", text=text, tool_calls=calls, provider_data=content)
