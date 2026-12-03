import logging
import time
from collections.abc import Callable

from redis.asyncio import Redis
from redis.exceptions import RedisError

from airport.application.rate_limit import RateLimitResult

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60


class RedisRateLimiter:
    """Fixed-window limiter: at most `limit` requests per client in each calendar minute.

    Each client has one counter per minute, e.g. "ratelimit:7:29187361". Every request adds 1.
    When the minute changes, the key name changes too, so the count starts again from zero.
    """

    def __init__(
        self,
        redis: Redis,
        limit: int,
        window_seconds: int = WINDOW_SECONDS,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._redis = redis
        self._limit = limit
        self._window_seconds = window_seconds
        self._clock = clock  # wall clock on purpose: windows must line up with real minutes

    async def hit(self, client_id: int, limit: int | None = None) -> RateLimitResult:
        # A key with its own limit uses it; every other key gets the global default.
        limit = self._limit if limit is None else limit
        now = self._clock()
        window = int(now // self._window_seconds)
        key = f"ratelimit:{client_id}:{window}"
        try:
            # MULTI/EXEC makes INCR and EXPIRE one atomic step. EXPIRE ... NX sets the lifetime
            # only on the first request of the window, so old counters clean themselves up.
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, self._window_seconds, nx=True)
                count, _ = await pipe.execute()
        except (RedisError, OSError):
            # Fail open: the limit protects the API, it is not part of its logic, so a Redis
            # outage must not take the whole API down with it.
            logger.warning("Redis is unavailable, rate limit skipped", exc_info=True)
            return RateLimitResult(allowed=True, retry_after=0)

        seconds_left = self._window_seconds - int(now % self._window_seconds)
        if count <= limit:
            return RateLimitResult(
                allowed=True,
                retry_after=0,
                limit=limit,
                remaining=limit - count,
                reset=seconds_left,
            )
        return RateLimitResult(
            allowed=False,
            retry_after=max(seconds_left, 1),
            limit=limit,
            remaining=0,
            reset=seconds_left,
        )
