from typing import Protocol

from airport.domain.airlines.entities import Airline, Airplane
from airport.domain.errors import NotFoundError


class AirlineRepository(Protocol):
    async def add(self, airline: Airline) -> Airline: ...

    async def get(self, airline_id: int) -> Airline | None: ...

    async def list_all(self, limit: int, offset: int) -> list[Airline]: ...

    async def update(self, airline: Airline) -> Airline: ...

    async def delete(self, airline_id: int) -> None: ...


class AirplaneRepository(Protocol):
    async def add(self, airplane: Airplane) -> Airplane: ...

    async def get(self, airplane_id: int) -> Airplane | None: ...

    async def list_all(self, limit: int, offset: int) -> list[Airplane]: ...

    async def update(self, airplane: Airplane) -> Airplane: ...

    async def delete(self, airplane_id: int) -> None: ...


class AirlineService:
    def __init__(self, airlines: AirlineRepository) -> None:
        self._airlines = airlines

    async def create(self, airline: Airline) -> Airline:
        return await self._airlines.add(airline)

    async def get(self, airline_id: int) -> Airline:
        airline = await self._airlines.get(airline_id)
        if airline is None:
            raise NotFoundError(f"Airline {airline_id} not found")
        return airline

    async def list_all(self, limit: int, offset: int) -> list[Airline]:
        return await self._airlines.list_all(limit, offset)

    async def update(self, airline_id: int, data: Airline) -> Airline:
        await self.get(airline_id)
        data.id = airline_id
        return await self._airlines.update(data)

    async def delete(self, airline_id: int) -> None:
        await self.get(airline_id)
        await self._airlines.delete(airline_id)


class AirplaneService:
    def __init__(self, airplanes: AirplaneRepository, airlines: AirlineRepository) -> None:
        self._airplanes = airplanes
        self._airlines = airlines

    async def _ensure_airline_exists(self, airline_id: int) -> None:
        if await self._airlines.get(airline_id) is None:
            raise NotFoundError(f"Airline {airline_id} not found")

    async def create(self, airplane: Airplane) -> Airplane:
        await self._ensure_airline_exists(airplane.airline_id)
        return await self._airplanes.add(airplane)

    async def get(self, airplane_id: int) -> Airplane:
        airplane = await self._airplanes.get(airplane_id)
        if airplane is None:
            raise NotFoundError(f"Airplane {airplane_id} not found")
        return airplane

    async def list_all(self, limit: int, offset: int) -> list[Airplane]:
        return await self._airplanes.list_all(limit, offset)

    async def update(self, airplane_id: int, data: Airplane) -> Airplane:
        await self.get(airplane_id)
        await self._ensure_airline_exists(data.airline_id)
        data.id = airplane_id
        return await self._airplanes.update(data)

    async def delete(self, airplane_id: int) -> None:
        await self.get(airplane_id)
        await self._airplanes.delete(airplane_id)
