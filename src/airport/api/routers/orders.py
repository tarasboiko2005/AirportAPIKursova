from typing import Annotated

from fastapi import APIRouter, Query, status

from airport.api.dependencies import ClientDep, OrderServiceDep
from airport.api.schemas.orders import OrderIn, OrderOut
from airport.domain.orders.entities import Order

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_order(body: OrderIn, client: ClientDep, service: OrderServiceDep) -> Order:
    return await service.create(client.id, body.ticket_ids)


@router.get("", response_model=list[OrderOut])
async def list_orders(
    client: ClientDep,
    service: OrderServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Order]:
    return await service.list_for_client(client.id, limit, offset)


@router.get("/{order_id}", response_model=OrderOut)
async def get_order(order_id: int, client: ClientDep, service: OrderServiceDep) -> Order:
    return await service.get(order_id, client.id)


@router.delete("/{order_id}", response_model=OrderOut)
async def cancel_order(order_id: int, client: ClientDep, service: OrderServiceDep) -> Order:
    """Cancel the order and free its seats. The cancelled order is returned, not deleted."""
    return await service.cancel(order_id, client.id)
