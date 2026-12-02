from typing import Annotated

from fastapi import APIRouter, Path

from airport.api.dependencies import WeatherServiceDep
from airport.api.schemas.weather import WeatherOut

router = APIRouter(tags=["weather"])


@router.get("/airports/{iata}/weather", response_model=WeatherOut)
async def get_airport_weather(
    iata: Annotated[str, Path(min_length=3, max_length=3, description="Airport IATA code")],
    service: WeatherServiceDep,
) -> WeatherOut:
    """Current weather at the airport. Answers 503 if the weather source is down."""
    result = await service.get_for_airport(iata.upper())
    return WeatherOut(
        airport_iata=result.airport.iata_code,
        city=result.airport.city,
        temperature_c=result.weather.temperature_c,
        wind_speed_kmh=result.weather.wind_speed_kmh,
        weather_code=result.weather.weather_code,
        description=result.weather.description,
        observed_at=result.weather.observed_at,
    )
