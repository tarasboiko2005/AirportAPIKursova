import asyncio
import logging

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger(__name__)

# A readiness check that hangs is worse than one that says "down": the caller (a load balancer,
# an uptime monitor) needs an answer quickly.
PROBE_TIMEOUT_SECONDS = 2.0


class DatabaseProbe:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def is_up(self) -> bool:
        try:
            async with asyncio.timeout(PROBE_TIMEOUT_SECONDS):
                async with self._sessions() as session:
                    await session.execute(text("SELECT 1"))
            return True
        except Exception:
            # The reason goes to the server log only; the public answer says just "down".
            logger.warning("Readiness: database check failed", exc_info=True)
            return False


class RedisProbe:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def is_up(self) -> bool:
        try:
            async with asyncio.timeout(PROBE_TIMEOUT_SECONDS):
                await self._redis.ping()
            return True
        except Exception:
            logger.warning("Readiness: Redis check failed", exc_info=True)
            return False
