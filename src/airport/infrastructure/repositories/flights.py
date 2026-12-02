from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from airport.domain.errors import NotFoundError
from airport.domain.flights.entities import Flight, Ticket, TicketStatus
from airport.infrastructure.db.models import AirportModel, FlightModel, TicketModel
from airport.infrastructure.repositories.common import as_utc, commit_or_raise_conflict


def _to_flight(model: FlightModel) -> Flight:
    return Flight(
        id=model.id,
        flight_number=model.flight_number,
        origin_id=model.origin_id,
        destination_id=model.destination_id,
        airplane_id=model.airplane_id,
        departure_time=as_utc(model.departure_time),
        arrival_time=as_utc(model.arrival_time),
        price=model.price,
    )


def _to_ticket(model: TicketModel) -> Ticket:
    return Ticket(
        id=model.id,
        flight_id=model.flight_id,
        seat=model.seat,
        price=model.price,
        status=TicketStatus(model.status),
    )


class SqlFlightRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, flight: Flight, seats: list[str]) -> Flight:
        model = FlightModel(
            flight_number=flight.flight_number,
            origin_id=flight.origin_id,
            destination_id=flight.destination_id,
            airplane_id=flight.airplane_id,
            departure_time=flight.departure_time,
            arrival_time=flight.arrival_time,
            price=flight.price,
        )
        self._session.add(model)
        await self._session.flush()  # assigns model.id, needed by the tickets below
        self._session.add_all(
            TicketModel(flight_id=model.id, seat=seat, price=flight.price) for seat in seats
        )
        await commit_or_raise_conflict(self._session, "Flight conflicts with existing data")
        return _to_flight(model)

    async def get(self, flight_id: int) -> Flight | None:
        model = await self._session.get(FlightModel, flight_id)
        return _to_flight(model) if model else None

    async def list_all(
        self,
        limit: int,
        offset: int,
        origin_iata: str | None,
        destination_iata: str | None,
        departure_date: date | None,
    ) -> list[Flight]:
        query = select(FlightModel)
        if origin_iata:
            origin = aliased(AirportModel)
            query = query.join(origin, FlightModel.origin_id == origin.id).where(
                origin.iata_code == origin_iata
            )
        if destination_iata:
            destination = aliased(AirportModel)
            query = query.join(destination, FlightModel.destination_id == destination.id).where(
                destination.iata_code == destination_iata
            )
        if departure_date:
            # The day is taken in UTC, the same zone the times are stored in.
            day_start = datetime.combine(departure_date, time.min, tzinfo=UTC)
            query = query.where(
                FlightModel.departure_time >= day_start,
                FlightModel.departure_time < day_start + timedelta(days=1),
            )
        query = query.order_by(FlightModel.departure_time, FlightModel.id)
        result = await self._session.scalars(query.limit(limit).offset(offset))
        return [_to_flight(model) for model in result]

    async def update(self, flight: Flight) -> Flight:
        model = await self._session.get(FlightModel, flight.id)
        if model is None:
            raise NotFoundError(f"Flight {flight.id} not found")
        model.flight_number = flight.flight_number
        model.origin_id = flight.origin_id
        model.destination_id = flight.destination_id
        model.departure_time = flight.departure_time
        model.arrival_time = flight.arrival_time
        # Tickets that already exist keep their price: a sold seat must not change cost.
        model.price = flight.price
        await commit_or_raise_conflict(self._session, "Flight conflicts with existing data")
        return _to_flight(model)

    async def delete(self, flight_id: int) -> None:
        model = await self._session.get(FlightModel, flight_id)
        if model is None:
            raise NotFoundError(f"Flight {flight_id} not found")
        await self._session.delete(model)
        await commit_or_raise_conflict(self._session, "Flight cannot be deleted")

    async def has_overlapping(
        self,
        airplane_id: int,
        departure_time: datetime,
        arrival_time: datetime,
        exclude_flight_id: int | None,
    ) -> bool:
        # Two intervals overlap when each one starts before the other ends.
        query = select(FlightModel.id).where(
            FlightModel.airplane_id == airplane_id,
            FlightModel.departure_time < arrival_time,
            FlightModel.arrival_time > departure_time,
        )
        if exclude_flight_id is not None:
            query = query.where(FlightModel.id != exclude_flight_id)
        return await self._session.scalar(query.limit(1)) is not None


class SqlTicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, ticket_id: int) -> Ticket | None:
        model = await self._session.get(TicketModel, ticket_id)
        return _to_ticket(model) if model else None

    async def list_for_flight(
        self, flight_id: int, status: TicketStatus | None, limit: int, offset: int
    ) -> list[Ticket]:
        query = select(TicketModel).where(TicketModel.flight_id == flight_id)
        if status:
            query = query.where(TicketModel.status == status.value)
        result = await self._session.scalars(
            query.order_by(TicketModel.id).limit(limit).offset(offset)
        )
        return [_to_ticket(model) for model in result]

    async def get_many(self, ticket_ids: list[int]) -> list[Ticket]:
        result = await self._session.scalars(
            select(TicketModel).where(TicketModel.id.in_(ticket_ids)).order_by(TicketModel.id)
        )
        return [_to_ticket(model) for model in result]

    async def count_not_available(self, flight_id: int) -> int:
        query = select(func.count(TicketModel.id)).where(
            TicketModel.flight_id == flight_id,
            TicketModel.status != TicketStatus.AVAILABLE.value,
        )
        return await self._session.scalar(query) or 0
