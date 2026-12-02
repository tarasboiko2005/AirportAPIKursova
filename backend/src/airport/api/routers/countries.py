from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from airport.api.dependencies import CountryServiceDep
from airport.api.schemas.geography import CountryIn, CountryOut
from airport.domain.geography.entities import Country

router = APIRouter(prefix="/countries", tags=["countries"])


@router.post("", response_model=CountryOut, status_code=status.HTTP_201_CREATED)
async def create_country(body: CountryIn, service: CountryServiceDep) -> Country:
    return await service.create(Country(**body.model_dump()))


@router.get("", response_model=list[CountryOut])
async def list_countries(
    service: CountryServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Country]:
    return await service.list_all(limit, offset)


@router.get("/{country_id}", response_model=CountryOut)
async def get_country(country_id: int, service: CountryServiceDep) -> Country:
    return await service.get(country_id)


@router.put("/{country_id}", response_model=CountryOut)
async def update_country(country_id: int, body: CountryIn, service: CountryServiceDep) -> Country:
    return await service.update(country_id, Country(**body.model_dump()))


@router.delete("/{country_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_country(country_id: int, service: CountryServiceDep) -> Response:
    await service.delete(country_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
