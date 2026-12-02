from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from airport.api.dependencies import AirportServiceDep
from airport.api.schemas.geography import AirportIn, AirportOut
from airport.domain.geography.entities import Airport

router = APIRouter(prefix="/airports", tags=["airports"])


@router.post("", response_model=AirportOut, status_code=status.HTTP_201_CREATED)
async def create_airport(body: AirportIn, service: AirportServiceDep) -> Airport:
    return await service.create(Airport(**body.model_dump()))


@router.get("", response_model=list[AirportOut])
async def list_airports(
    service: AirportServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Airport]:
    return await service.list_all(limit, offset)


@router.get("/{airport_id}", response_model=AirportOut)
async def get_airport(airport_id: int, service: AirportServiceDep) -> Airport:
    return await service.get(airport_id)


@router.put("/{airport_id}", response_model=AirportOut)
async def update_airport(airport_id: int, body: AirportIn, service: AirportServiceDep) -> Airport:
    return await service.update(airport_id, Airport(**body.model_dump()))


@router.delete("/{airport_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_airport(airport_id: int, service: AirportServiceDep) -> Response:
    await service.delete(airport_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
