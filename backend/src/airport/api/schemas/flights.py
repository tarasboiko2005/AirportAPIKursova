from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from airport.domain.flights.entities import TicketStatus


class FlightIn(BaseModel):
    flight_number: str = Field(min_length=1, max_length=10)
    origin_id: int
    destination_id: int
    airplane_id: int
    # AwareDatetime rejects times without a timezone, so "10:00" is never ambiguous.
    departure_time: AwareDatetime
    arrival_time: AwareDatetime
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class FlightOut(FlightIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    flight_id: int
    seat: str
    price: Decimal
    status: TicketStatus
