import time
from collections.abc import Callable

from airport.application.weather import WeatherProvider
from airport.domain.geography.weather import Weather


class CachedWeatherProvider:
    """Remembers an answer for a few minutes, so repeated requests do not hit Open-Meteo.

    The cache lives in this process's memory: simple, and good enough because the weather
    changes slowly. Failed requests are never cached, the next call tries the service again.
    """

    def __init__(
        self,
        provider: WeatherProvider,
        ttl_seconds: int,
        # monotonic never jumps back when the system clock changes; tests pass a fake clock
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._provider = provider
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._cache: dict[tuple[float, float], tuple[float, Weather]] = {}

    async def get_current(self, latitude: float, longitude: float) -> Weather:
        # Rounding to ~1 km: two nearby points share one answer.
        key = (round(latitude, 2), round(longitude, 2))
        cached = self._cache.get(key)
        if cached is not None and cached[0] > self._clock():
            return cached[1]

        weather = await self._provider.get_current(latitude, longitude)
        self._cache[key] = (self._clock() + self._ttl_seconds, weather)
        return weather
