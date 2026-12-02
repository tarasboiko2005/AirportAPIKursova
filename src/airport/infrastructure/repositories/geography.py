from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.domain.errors import NotFoundError
from airport.domain.geography.entities import Country
from airport.infrastructure.db.models import CountryModel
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
