from typing import Protocol

from airport.domain.errors import NotFoundError
from airport.domain.geography.entities import Country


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
