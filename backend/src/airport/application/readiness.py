import asyncio
from dataclasses import dataclass
from typing import Literal, Protocol


class DependencyProbe(Protocol):
    async def is_up(self) -> bool:
        """True if the dependency answers quickly. Never raises: any failure means False."""
        ...


@dataclass(frozen=True)
class ReadinessReport:
    database: bool
    redis: bool

    @property
    def status(self) -> Literal["ok", "degraded", "down"]:
        # The database holds all the data, so without it the API cannot do its job. Redis only
        # backs the rate limit, which skips itself when Redis is away: the API still works.
        if not self.database:
            return "down"
        return "ok" if self.redis else "degraded"


class ReadinessService:
    def __init__(self, database: DependencyProbe, redis: DependencyProbe) -> None:
        self._database = database
        self._redis = redis

    async def check(self) -> ReadinessReport:
        # Both probes run at the same time, so a slow one does not delay the other.
        database_up, redis_up = await asyncio.gather(self._database.is_up(), self._redis.is_up())
        return ReadinessReport(database=database_up, redis=redis_up)
