from dataclasses import dataclass
from typing import Protocol


@dataclass
class RateLimitResult:
    allowed: bool
    retry_after: int  # seconds until the counter resets; meaningful when allowed is False
    # The next three values feed the X-RateLimit-* headers. limit is None when the counter could
    # not be read (Redis is down): then there is nothing true to report and no headers are sent.
    limit: int | None = None
    remaining: int = 0
    reset: int = 0  # seconds until the counter starts again


class RateLimiter(Protocol):
    async def hit(self, client_id: int, limit: int | None = None) -> RateLimitResult:
        """Count one request of this client and say whether it is still within the limit.

        limit is the client's own allowance per minute; None means the global default.
        """
        ...
