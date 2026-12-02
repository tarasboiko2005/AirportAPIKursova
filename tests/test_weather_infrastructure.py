from datetime import UTC, datetime

import httpx
import pytest

from airport.domain.errors import ServiceUnavailableError
from airport.domain.geography.weather import Weather
from airport.infrastructure.open_meteo import OpenMeteoGateway
from airport.infrastructure.weather_cache import CachedWeatherProvider

GOOD_ANSWER = {
    "current": {
        "time": "2027-01-01T12:00",
        "temperature_2m": -3.4,
        "wind_speed_10m": 14.8,
        "weather_code": 71,
    }
}


def make_gateway(handler) -> OpenMeteoGateway:
    return OpenMeteoGateway(transport=httpx.MockTransport(handler))


async def test_gateway_reads_current_weather() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=GOOD_ANSWER)

    weather = await make_gateway(handler).get_current(50.34, 30.89)

    assert weather.temperature_c == -3.4
    assert weather.wind_speed_kmh == 14.8
    assert weather.weather_code == 71
    assert weather.observed_at == datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
    assert seen["params"]["latitude"] == "50.34"
    assert seen["params"]["longitude"] == "30.89"
    assert seen["params"]["timezone"] == "UTC"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, json={"reason": "boom"}),
        httpx.Response(429, json={"reason": "too many requests"}),
        httpx.Response(200, text="<html>not json</html>"),
        httpx.Response(200, json={"unexpected": True}),
        httpx.Response(200, json={"current": {"temperature_2m": 1}}),
    ],
)
async def test_gateway_turns_bad_answers_into_service_unavailable(response: httpx.Response) -> None:
    with pytest.raises(ServiceUnavailableError):
        await make_gateway(lambda request: response).get_current(0, 0)


async def test_gateway_turns_timeouts_into_service_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow")

    with pytest.raises(ServiceUnavailableError):
        await make_gateway(handler).get_current(0, 0)


class CountingProvider:
    def __init__(self) -> None:
        self.calls = 0
        self.fail = False

    async def get_current(self, latitude: float, longitude: float) -> Weather:
        self.calls += 1
        if self.fail:
            raise ServiceUnavailableError("Weather service is unavailable")
        return Weather(1.0, 2.0, 0, datetime(2027, 1, 1, tzinfo=UTC))


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_cache_reuses_an_answer_until_it_gets_old() -> None:
    provider, clock = CountingProvider(), FakeClock()
    cache = CachedWeatherProvider(provider, ttl_seconds=600, clock=clock)

    await cache.get_current(50.341, 30.894)
    await cache.get_current(50.342, 30.893)  # a point about 100 m away shares the answer
    assert provider.calls == 1

    clock.now += 599
    await cache.get_current(50.34, 30.89)
    assert provider.calls == 1

    clock.now += 2
    await cache.get_current(50.34, 30.89)
    assert provider.calls == 2


async def test_cache_keeps_different_places_apart() -> None:
    provider = CountingProvider()
    cache = CachedWeatherProvider(provider, ttl_seconds=600, clock=FakeClock())

    await cache.get_current(50.34, 30.89)
    await cache.get_current(49.81, 23.95)

    assert provider.calls == 2


async def test_failures_are_not_cached() -> None:
    provider, clock = CountingProvider(), FakeClock()
    cache = CachedWeatherProvider(provider, ttl_seconds=600, clock=clock)
    provider.fail = True

    with pytest.raises(ServiceUnavailableError):
        await cache.get_current(50.34, 30.89)

    provider.fail = False
    await cache.get_current(50.34, 30.89)
    assert provider.calls == 2
