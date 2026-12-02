from dataclasses import dataclass
from typing import Protocol

from airport.application.geography import AirportRepository
from airport.domain.errors import NotFoundError
from airport.domain.geography.entities import Airport
from airport.domain.geography.weather import Weather


class WeatherProvider(Protocol):
    async def get_current(self, latitude: float, longitude: float) -> Weather:
        """Current weather at a point. Raises ServiceUnavailableError if the source fails."""
        ...


@dataclass
class AirportWeather:
    airport: Airport
    weather: Weather


class WeatherService:
    def __init__(self, airports: AirportRepository, provider: WeatherProvider) -> None:
        self._airports = airports
        self._provider = provider

    async def get_for_airport(self, iata_code: str) -> AirportWeather:
        airport = await self._airports.get_by_iata(iata_code)
        if airport is None:
            raise NotFoundError(f"Airport {iata_code} not found")
        weather = await self._provider.get_current(airport.latitude, airport.longitude)
        return AirportWeather(airport, weather)
