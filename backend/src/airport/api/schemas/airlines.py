from pydantic import BaseModel, ConfigDict, Field

from airport.api.schemas.types import AirlineIata


class AirlineIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    iata_code: AirlineIata


class AirlineOut(AirlineIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class AirplaneIn(BaseModel):
    registration: str = Field(min_length=1, max_length=20)
    model: str = Field(min_length=1, max_length=100)
    airline_id: int
    seats_count: int = Field(gt=0, le=1000)


class AirplaneOut(AirplaneIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
