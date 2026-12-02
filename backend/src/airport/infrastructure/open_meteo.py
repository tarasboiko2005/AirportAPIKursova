import logging
from datetime import UTC, datetime

import httpx

from airport.domain.errors import ServiceUnavailableError
from airport.domain.geography.weather import Weather

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_SECONDS = 5


class OpenMeteoGateway:
    """Current weather from Open-Meteo, a free service that needs no API key."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport  # tests pass a fake transport here, nothing reaches the network

    async def get_current(self, latitude: float, longitude: float) -> Weather:
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,wind_speed_10m,weather_code",
            "wind_speed_unit": "kmh",
            "timezone": "UTC",
        }
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=TIMEOUT_SECONDS
            ) as client:
                response = await client.get(OPEN_METEO_URL, params=params)
        except httpx.HTTPError as exc:
            # Covers timeouts, connection errors and everything else httpx can raise.
            logger.warning("Open-Meteo is unreachable: %s", type(exc).__name__)
            raise ServiceUnavailableError("Weather service is unavailable") from exc

        if response.status_code >= 400:
            logger.warning("Open-Meteo returned %s", response.status_code)
            raise ServiceUnavailableError("Weather service is unavailable")

        try:
            current = response.json()["current"]
            return Weather(
                temperature_c=float(current["temperature_2m"]),
                wind_speed_kmh=float(current["wind_speed_10m"]),
                weather_code=int(current["weather_code"]),
                # We asked for timezone=UTC, so the time has no offset in the answer.
                observed_at=datetime.fromisoformat(current["time"]).replace(tzinfo=UTC),
            )
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Open-Meteo sent an unexpected answer: %s", type(exc).__name__)
            raise ServiceUnavailableError("Weather service returned an unexpected answer") from exc
