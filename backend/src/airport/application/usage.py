from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

USAGE_WINDOW = timedelta(hours=24)
TOP_ENDPOINTS = 5


@dataclass(frozen=True)
class EndpointUsage:
    method: str
    endpoint: str  # the route template, e.g. "/flights/{flight_id}"
    requests: int


@dataclass(frozen=True)
class UsageReport:
    """What one API key did in the window. A read model: it holds numbers, no business rules."""

    since: datetime
    total_requests: int
    by_status: dict[int, int]
    top_endpoints: list[EndpointUsage]
    average_duration_ms: float | None  # None when there were no requests
    last_request_at: datetime | None  # over all time, not only the window


class UsageRepository(Protocol):
    async def usage_since(self, api_key_id: int, since: datetime, top: int) -> UsageReport:
        """Statistics of one key's requests since the given moment."""
        ...


class UsageService:
    def __init__(self, repository: UsageRepository) -> None:
        self._repository = repository

    async def for_client(self, api_key_id: int) -> UsageReport:
        # The key id comes from the authenticated request, so a client sees only its own numbers.
        since = datetime.now(UTC) - USAGE_WINDOW
        return await self._repository.usage_since(api_key_id, since, TOP_ENDPOINTS)
