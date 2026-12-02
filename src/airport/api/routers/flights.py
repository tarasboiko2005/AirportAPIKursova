from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from airport.api.dependencies import FlightServiceDep
from airport.api.schemas.flights import FlightIn, FlightOut, TicketOut
from airport.domain.flights.entities import Flight, Ticket, TicketStatus

router = APIRouter(prefix="/flights", tags=["flights"])

LimitQuery = Annotated[int, Query(ge=1, le=200)]
OffsetQuery = Annotated[int, Query(ge=0)]


@router.post("", response_model=FlightOut, status_code=status.HTTP_201_CREATED)
async def create_flight(body: FlightIn, service: FlightServiceDep) -> Flight:
    return await service.create(Flight(**body.model_dump()))


@router.get("", response_model=list[FlightOut])
async def search_flights(
    service: FlightServiceDep,
    origin: Annotated[
        str | None, Query(min_length=3, max_length=3, description="IATA code")
    ] = None,
    destination: Annotated[
        str | None, Query(min_length=3, max_length=3, description="IATA code")
    ] = None,
    departure_date: Annotated[
        date | None, Query(alias="date", description="Departure day (UTC), YYYY-MM-DD")
    ] = None,
    limit: LimitQuery = 50,
    offset: OffsetQuery = 0,
) -> list[Flight]:
    return await service.list_all(
        limit,
        offset,
        origin_iata=origin.upper() if origin else None,
        destination_iata=destination.upper() if destination else None,
        departure_date=departure_date,
    )


@router.get("/{flight_id}", response_model=FlightOut)
async def get_flight(flight_id: int, service: FlightServiceDep) -> Flight:
    return await service.get(flight_id)


@router.put("/{flight_id}", response_model=FlightOut)
async def update_flight(flight_id: int, body: FlightIn, service: FlightServiceDep) -> Flight:
    return await service.update(flight_id, Flight(**body.model_dump()))


@router.delete("/{flight_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_flight(flight_id: int, service: FlightServiceDep) -> Response:
    await service.delete(flight_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{flight_id}/tickets", response_model=list[TicketOut])
async def list_flight_tickets(
    flight_id: int,
    service: FlightServiceDep,
    # "status" is also the name of the fastapi module imported above, hence the alias.
    ticket_status: Annotated[TicketStatus | None, Query(alias="status")] = None,
    limit: LimitQuery = 200,
    offset: OffsetQuery = 0,
) -> list[Ticket]:
    return await service.list_tickets(flight_id, ticket_status, limit, offset)
