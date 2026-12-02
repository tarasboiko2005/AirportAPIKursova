from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.domain.errors import NotFoundError
from airport.domain.geography.entities import Airport, Country
from airport.infrastructure.db.models import AirportModel, CountryModel
from airport.infrastructure.repositories.common import commit_or_raise_conflict


def _to_country(model: CountryModel) -> Country:
    return Country(id=model.id, name=model.name, code=model.code)


class SqlCountryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, country: Country) -> Country:
        model = CountryModel(name=country.name, code=country.code)
        self._session.add(model)
        await commit_or_raise_conflict(self._session, f"Country code '{country.code}' is taken")
        return _to_country(model)

    async def get(self, country_id: int) -> Country | None:
        model = await self._session.get(CountryModel, country_id)
        return _to_country(model) if model else None

    async def list_all(self, limit: int, offset: int) -> list[Country]:
        query = select(CountryModel).order_by(CountryModel.id).limit(limit).offset(offset)
        result = await self._session.scalars(query)
        return [_to_country(model) for model in result]

    async def update(self, country: Country) -> Country:
        model = await self._session.get(CountryModel, country.id)
        if model is None:
            raise NotFoundError(f"Country {country.id} not found")
        model.name = country.name
        model.code = country.code
        await commit_or_raise_conflict(self._session, f"Country code '{country.code}' is taken")
        return _to_country(model)

    async def delete(self, country_id: int) -> None:
        model = await self._session.get(CountryModel, country_id)
        if model is None:
            raise NotFoundError(f"Country {country_id} not found")
        await self._session.delete(model)
        await commit_or_raise_conflict(
            self._session, "Country is used by other records and cannot be deleted"
        )


def _to_airport(model: AirportModel) -> Airport:
    return Airport(
        id=model.id,
        name=model.name,
        iata_code=model.iata_code,
        city=model.city,
        country_id=model.country_id,
        latitude=model.latitude,
        longitude=model.longitude,
    )


class SqlAirportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, airport: Airport) -> Airport:
        model = AirportModel(
            name=airport.name,
            iata_code=airport.iata_code,
            city=airport.city,
            country_id=airport.country_id,
            latitude=airport.latitude,
            longitude=airport.longitude,
        )
        self._session.add(model)
        await commit_or_raise_conflict(self._session, f"IATA code '{airport.iata_code}' is taken")
        return _to_airport(model)

    async def get(self, airport_id: int) -> Airport | None:
        model = await self._session.get(AirportModel, airport_id)
        return _to_airport(model) if model else None

    async def get_by_iata(self, iata_code: str) -> Airport | None:
        query = select(AirportModel).where(AirportModel.iata_code == iata_code)
        model = await self._session.scalar(query)
        return _to_airport(model) if model else None

    async def list_all(self, limit: int, offset: int) -> list[Airport]:
        query = select(AirportModel).order_by(AirportModel.id).limit(limit).offset(offset)
        result = await self._session.scalars(query)
        return [_to_airport(model) for model in result]

    async def update(self, airport: Airport) -> Airport:
        model = await self._session.get(AirportModel, airport.id)
        if model is None:
            raise NotFoundError(f"Airport {airport.id} not found")
        model.name = airport.name
        model.iata_code = airport.iata_code
        model.city = airport.city
        model.country_id = airport.country_id
        model.latitude = airport.latitude
        model.longitude = airport.longitude
        await commit_or_raise_conflict(self._session, f"IATA code '{airport.iata_code}' is taken")
        return _to_airport(model)

    async def delete(self, airport_id: int) -> None:
        model = await self._session.get(AirportModel, airport_id)
        if model is None:
            raise NotFoundError(f"Airport {airport_id} not found")
        await self._session.delete(model)
        await commit_or_raise_conflict(
            self._session, "Airport is used by other records and cannot be deleted"
        )
