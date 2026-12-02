from typing import Protocol

from airport.domain.errors import NotFoundError
from airport.domain.geography.entities import Airport, Country


class CountryRepository(Protocol):
    async def add(self, country: Country) -> Country: ...

    async def get(self, country_id: int) -> Country | None: ...

    async def list_all(self, limit: int, offset: int) -> list[Country]: ...

    async def update(self, country: Country) -> Country: ...

    async def delete(self, country_id: int) -> None: ...


class CountryService:
    def __init__(self, countries: CountryRepository) -> None:
        self._countries = countries

    async def create(self, country: Country) -> Country:
        return await self._countries.add(country)

    async def get(self, country_id: int) -> Country:
        country = await self._countries.get(country_id)
        if country is None:
            raise NotFoundError(f"Country {country_id} not found")
        return country

    async def list_all(self, limit: int, offset: int) -> list[Country]:
        return await self._countries.list_all(limit, offset)

    async def update(self, country_id: int, data: Country) -> Country:
        await self.get(country_id)  # raises NotFoundError if missing
        data.id = country_id
        return await self._countries.update(data)

    async def delete(self, country_id: int) -> None:
        await self.get(country_id)
        await self._countries.delete(country_id)


class AirportRepository(Protocol):
    async def add(self, airport: Airport) -> Airport: ...

    async def get(self, airport_id: int) -> Airport | None: ...

    async def get_by_iata(self, iata_code: str) -> Airport | None: ...

    async def list_all(self, limit: int, offset: int) -> list[Airport]: ...

    async def update(self, airport: Airport) -> Airport: ...

    async def delete(self, airport_id: int) -> None: ...


class AirportService:
    def __init__(self, airports: AirportRepository, countries: CountryRepository) -> None:
        self._airports = airports
        self._countries = countries

    async def _ensure_country_exists(self, country_id: int) -> None:
        if await self._countries.get(country_id) is None:
            raise NotFoundError(f"Country {country_id} not found")

    async def create(self, airport: Airport) -> Airport:
        await self._ensure_country_exists(airport.country_id)
        return await self._airports.add(airport)

    async def get(self, airport_id: int) -> Airport:
        airport = await self._airports.get(airport_id)
        if airport is None:
            raise NotFoundError(f"Airport {airport_id} not found")
        return airport

    async def list_all(self, limit: int, offset: int) -> list[Airport]:
        return await self._airports.list_all(limit, offset)

    async def update(self, airport_id: int, data: Airport) -> Airport:
        await self.get(airport_id)
        await self._ensure_country_exists(data.country_id)
        data.id = airport_id
        return await self._airports.update(data)

    async def delete(self, airport_id: int) -> None:
        await self.get(airport_id)
        await self._airports.delete(airport_id)
