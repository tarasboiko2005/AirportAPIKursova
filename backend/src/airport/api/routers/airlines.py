from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from airport.api.dependencies import AirlineServiceDep
from airport.api.schemas.airlines import AirlineIn, AirlineOut
from airport.domain.airlines.entities import Airline

router = APIRouter(prefix="/airlines", tags=["airlines"])


@router.post("", response_model=AirlineOut, status_code=status.HTTP_201_CREATED)
async def create_airline(body: AirlineIn, service: AirlineServiceDep) -> Airline:
    return await service.create(Airline(**body.model_dump()))


@router.get("", response_model=list[AirlineOut])
async def list_airlines(
    service: AirlineServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Airline]:
    return await service.list_all(limit, offset)


@router.get("/{airline_id}", response_model=AirlineOut)
async def get_airline(airline_id: int, service: AirlineServiceDep) -> Airline:
    return await service.get(airline_id)


@router.put("/{airline_id}", response_model=AirlineOut)
async def update_airline(airline_id: int, body: AirlineIn, service: AirlineServiceDep) -> Airline:
    return await service.update(airline_id, Airline(**body.model_dump()))


@router.delete("/{airline_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_airline(airline_id: int, service: AirlineServiceDep) -> Response:
    await service.delete(airline_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
