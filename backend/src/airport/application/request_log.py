from datetime import datetime
from typing import Protocol


class RequestLog(Protocol):
    async def write(
        self,
        api_key_id: int | None,
        method: str,
        path: str,
        status_code: int,
        duration_ms: float,
        created_at: datetime,
        request_id: str | None = None,
        route: str | None = None,
    ) -> None:
        """Record one handled request. Never receives the key itself, only the client id."""
        ...
