from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from airport.api.dependencies import AirplaneServiceDep
from airport.api.schemas.airlines import AirplaneIn, AirplaneOut
from airport.domain.airlines.entities import Airplane

router = APIRouter(prefix="/airplanes", tags=["airplanes"])


@router.post("", response_model=AirplaneOut, status_code=status.HTTP_201_CREATED)
async def create_airplane(body: AirplaneIn, service: AirplaneServiceDep) -> Airplane:
    return await service.create(Airplane(**body.model_dump()))


@router.get("", response_model=list[AirplaneOut])
async def list_airplanes(
    service: AirplaneServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Airplane]:
    return await service.list_all(limit, offset)


@router.get("/{airplane_id}", response_model=AirplaneOut)
async def get_airplane(airplane_id: int, service: AirplaneServiceDep) -> Airplane:
    return await service.get(airplane_id)


@router.put("/{airplane_id}", response_model=AirplaneOut)
async def update_airplane(
    airplane_id: int, body: AirplaneIn, service: AirplaneServiceDep
) -> Airplane:
    return await service.update(airplane_id, Airplane(**body.model_dump()))


@router.delete("/{airplane_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_airplane(airplane_id: int, service: AirplaneServiceDep) -> Response:
    await service.delete(airplane_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
