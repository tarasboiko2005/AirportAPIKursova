from pydantic import BaseModel, ConfigDict, Field

from airport.api.schemas.types import AirportIata, CountryCode


class CountryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    code: CountryCode


class CountryOut(CountryIn):
    # from_attributes lets FastAPI build the response from the domain dataclass.
    model_config = ConfigDict(from_attributes=True)

    id: int


class AirportIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    iata_code: AirportIata
    city: str = Field(min_length=1, max_length=100)
    country_id: int
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class AirportOut(AirportIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
