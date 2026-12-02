from dataclasses import dataclass
from typing import Protocol


@dataclass
class RateLimitResult:
    allowed: bool
    retry_after: int  # seconds until the counter resets; meaningful when allowed is False


class RateLimiter(Protocol):
    async def hit(self, client_id: int) -> RateLimitResult:
        """Count one request of this client and say whether it is still within the limit."""
        ...
