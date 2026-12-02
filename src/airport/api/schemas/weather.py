from datetime import datetime

from pydantic import BaseModel


class WeatherOut(BaseModel):
    airport_iata: str
    city: str
    temperature_c: float
    wind_speed_kmh: float
    weather_code: int
    description: str
    observed_at: datetime
    source: str = "open-meteo"
