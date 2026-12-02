from datetime import date, datetime
from typing import Protocol

from airport.application.airlines import AirplaneRepository
from airport.application.geography import AirportRepository
from airport.domain.errors import ConflictError, NotFoundError
from airport.domain.flights.entities import Flight, Ticket, TicketStatus, generate_seats


class FlightRepository(Protocol):
    async def add(self, flight: Flight, seats: list[str]) -> Flight:
        """Save the flight together with one available ticket per seat, in one transaction."""
        ...

    async def get(self, flight_id: int) -> Flight | None: ...

    async def list_all(
        self,
        limit: int,
        offset: int,
        origin_iata: str | None,
        destination_iata: str | None,
        departure_date: date | None,
    ) -> list[Flight]: ...

    async def update(self, flight: Flight) -> Flight: ...

    async def delete(self, flight_id: int) -> None: ...

    async def has_overlapping(
        self,
        airplane_id: int,
        departure_time: datetime,
        arrival_time: datetime,
        exclude_flight_id: int | None,
    ) -> bool: ...


class TicketRepository(Protocol):
    async def get(self, ticket_id: int) -> Ticket | None: ...

    async def get_many(self, ticket_ids: list[int]) -> list[Ticket]: ...

    async def list_for_flight(
        self, flight_id: int, status: TicketStatus | None, limit: int, offset: int
    ) -> list[Ticket]: ...

    async def count_not_available(self, flight_id: int) -> int: ...


class FlightService:
    def __init__(
        self,
        flights: FlightRepository,
        tickets: TicketRepository,
        airports: AirportRepository,
        airplanes: AirplaneRepository,
    ) -> None:
        self._flights = flights
        self._tickets = tickets
        self._airports = airports
        self._airplanes = airplanes

    async def _ensure_airports_exist(self, flight: Flight) -> None:
        for airport_id in (flight.origin_id, flight.destination_id):
            if await self._airports.get(airport_id) is None:
                raise NotFoundError(f"Airport {airport_id} not found")

    async def _ensure_airplane_is_free(self, flight: Flight, exclude_flight_id: int | None) -> None:
        busy = await self._flights.has_overlapping(
            flight.airplane_id, flight.departure_time, flight.arrival_time, exclude_flight_id
        )
        if busy:
            raise ConflictError(f"Airplane {flight.airplane_id} is already used by another flight")

    async def create(self, flight: Flight) -> Flight:
        await self._ensure_airports_exist(flight)
        airplane = await self._airplanes.get(flight.airplane_id)
        if airplane is None:
            raise NotFoundError(f"Airplane {flight.airplane_id} not found")
        await self._ensure_airplane_is_free(flight, exclude_flight_id=None)
        return await self._flights.add(flight, generate_seats(airplane.seats_count))

    async def get(self, flight_id: int) -> Flight:
        flight = await self._flights.get(flight_id)
        if flight is None:
            raise NotFoundError(f"Flight {flight_id} not found")
        return flight

    async def list_all(
        self,
        limit: int,
        offset: int,
        origin_iata: str | None = None,
        destination_iata: str | None = None,
        departure_date: date | None = None,
    ) -> list[Flight]:
        return await self._flights.list_all(
            limit, offset, origin_iata, destination_iata, departure_date
        )

    async def update(self, flight_id: int, data: Flight) -> Flight:
        existing = await self.get(flight_id)
        # Tickets were generated for the old plane's seats, so the plane cannot be swapped.
        if data.airplane_id != existing.airplane_id:
            raise ConflictError("The airplane of a flight cannot be changed")
        await self._ensure_airports_exist(data)
        await self._ensure_airplane_is_free(data, exclude_flight_id=flight_id)
        data.id = flight_id
        return await self._flights.update(data)

    async def delete(self, flight_id: int) -> None:
        await self.get(flight_id)
        if await self._tickets.count_not_available(flight_id) > 0:
            raise ConflictError("Flight has booked or sold tickets and cannot be deleted")
        await self._flights.delete(flight_id)

    async def list_tickets(
        self, flight_id: int, status: TicketStatus | None, limit: int, offset: int
    ) -> list[Ticket]:
        await self.get(flight_id)
        return await self._tickets.list_for_flight(flight_id, status, limit, offset)


class TicketService:
    def __init__(self, tickets: TicketRepository) -> None:
        self._tickets = tickets

    async def get(self, ticket_id: int) -> Ticket:
        ticket = await self._tickets.get(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} not found")
        return ticket
