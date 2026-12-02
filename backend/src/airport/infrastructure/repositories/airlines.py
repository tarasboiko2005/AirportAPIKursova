from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.domain.airlines.entities import Airline, Airplane
from airport.domain.errors import NotFoundError
from airport.infrastructure.db.models import AirlineModel, AirplaneModel
from airport.infrastructure.repositories.common import commit_or_raise_conflict


def _to_airline(model: AirlineModel) -> Airline:
    return Airline(id=model.id, name=model.name, iata_code=model.iata_code)


def _to_airplane(model: AirplaneModel) -> Airplane:
    return Airplane(
        id=model.id,
        registration=model.registration,
        model=model.model,
        airline_id=model.airline_id,
        seats_count=model.seats_count,
    )


class SqlAirlineRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, airline: Airline) -> Airline:
        model = AirlineModel(name=airline.name, iata_code=airline.iata_code)
        self._session.add(model)
        await commit_or_raise_conflict(self._session, f"IATA code '{airline.iata_code}' is taken")
        return _to_airline(model)

    async def get(self, airline_id: int) -> Airline | None:
        model = await self._session.get(AirlineModel, airline_id)
        return _to_airline(model) if model else None

    async def list_all(self, limit: int, offset: int) -> list[Airline]:
        query = select(AirlineModel).order_by(AirlineModel.id).limit(limit).offset(offset)
        result = await self._session.scalars(query)
        return [_to_airline(model) for model in result]

    async def update(self, airline: Airline) -> Airline:
        model = await self._session.get(AirlineModel, airline.id)
        if model is None:
            raise NotFoundError(f"Airline {airline.id} not found")
        model.name = airline.name
        model.iata_code = airline.iata_code
        await commit_or_raise_conflict(self._session, f"IATA code '{airline.iata_code}' is taken")
        return _to_airline(model)

    async def delete(self, airline_id: int) -> None:
        model = await self._session.get(AirlineModel, airline_id)
        if model is None:
            raise NotFoundError(f"Airline {airline_id} not found")
        await self._session.delete(model)
        await commit_or_raise_conflict(
            self._session, "Airline is used by other records and cannot be deleted"
        )


class SqlAirplaneRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, airplane: Airplane) -> Airplane:
        model = AirplaneModel(
            registration=airplane.registration,
            model=airplane.model,
            airline_id=airplane.airline_id,
            seats_count=airplane.seats_count,
        )
        self._session.add(model)
        await commit_or_raise_conflict(
            self._session, f"Registration '{airplane.registration}' is taken"
        )
        return _to_airplane(model)

    async def get(self, airplane_id: int) -> Airplane | None:
        model = await self._session.get(AirplaneModel, airplane_id)
        return _to_airplane(model) if model else None

    async def list_all(self, limit: int, offset: int) -> list[Airplane]:
        query = select(AirplaneModel).order_by(AirplaneModel.id).limit(limit).offset(offset)
        result = await self._session.scalars(query)
        return [_to_airplane(model) for model in result]

    async def update(self, airplane: Airplane) -> Airplane:
        model = await self._session.get(AirplaneModel, airplane.id)
        if model is None:
            raise NotFoundError(f"Airplane {airplane.id} not found")
        model.registration = airplane.registration
        model.model = airplane.model
        model.airline_id = airplane.airline_id
        model.seats_count = airplane.seats_count
        await commit_or_raise_conflict(
            self._session, f"Registration '{airplane.registration}' is taken"
        )
        return _to_airplane(model)

    async def delete(self, airplane_id: int) -> None:
        model = await self._session.get(AirplaneModel, airplane_id)
        if model is None:
            raise NotFoundError(f"Airplane {airplane_id} not found")
        await self._session.delete(model)
        await commit_or_raise_conflict(
            self._session, "Airplane is used by other records and cannot be deleted"
        )
