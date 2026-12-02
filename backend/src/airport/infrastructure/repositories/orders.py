from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from airport.domain.errors import ConflictError, NotFoundError
from airport.domain.flights.entities import Ticket, TicketStatus
from airport.domain.orders.entities import Order, OrderStatus
from airport.infrastructure.db.models import OrderModel, TicketModel
from airport.infrastructure.repositories.common import as_utc
from airport.infrastructure.repositories.flights import to_ticket


def _to_order(model: OrderModel, tickets: list[Ticket]) -> Order:
    return Order(
        id=model.id,
        api_key_id=model.api_key_id,
        tickets=tickets,
        total_price=model.total_price,
        created_at=as_utc(model.created_at),
        expires_at=as_utc(model.expires_at),
        status=OrderStatus(model.status),
    )


class SqlOrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _build_orders(self, models: Sequence[OrderModel]) -> list[Order]:
        """Attach tickets to orders with one query instead of one query per order."""
        tickets_by_order: dict[int, list[Ticket]] = defaultdict(list)
        if models:
            query = (
                select(TicketModel)
                .where(TicketModel.order_id.in_([model.id for model in models]))
                .order_by(TicketModel.id)
            )
            for ticket in await self._session.scalars(query):
                tickets_by_order[ticket.order_id].append(to_ticket(ticket))
        return [_to_order(model, tickets_by_order[model.id]) for model in models]

    async def add(self, order: Order) -> Order:
        model = OrderModel(
            api_key_id=order.api_key_id,
            status=order.status.value,
            created_at=order.created_at,
            expires_at=order.expires_at,
            total_price=order.total_price,
        )
        self._session.add(model)
        await self._session.flush()  # assigns model.id

        # Claim the seats with one conditional UPDATE. If two clients book the same seat at the
        # same moment, only one UPDATE matches the row while it is still 'available'.
        ticket_ids = [ticket.id for ticket in order.tickets]
        result = await self._session.execute(
            update(TicketModel)
            .where(TicketModel.id.in_(ticket_ids), TicketModel.status == "available")
            .values(status=TicketStatus.BOOKED.value, order_id=model.id)
        )
        if result.rowcount != len(ticket_ids):
            await self._session.rollback()
            raise ConflictError("Some seats were taken a moment ago, please choose others")

        await self._session.commit()
        order.id = model.id
        return order

    async def get(self, order_id: int) -> Order | None:
        model = await self._session.get(OrderModel, order_id)
        if model is None:
            return None
        return (await self._build_orders([model]))[0]

    async def list_for_client(self, api_key_id: int, limit: int, offset: int) -> list[Order]:
        query = (
            select(OrderModel)
            .where(OrderModel.api_key_id == api_key_id)
            .order_by(OrderModel.id.desc())  # newest first
            .limit(limit)
            .offset(offset)
        )
        models = (await self._session.scalars(query)).all()
        return await self._build_orders(models)

    async def list_overdue(self, now: datetime) -> list[Order]:
        query = select(OrderModel).where(
            OrderModel.status == OrderStatus.BOOKED.value, OrderModel.expires_at <= now
        )
        models = (await self._session.scalars(query)).all()
        return await self._build_orders(models)

    async def save(self, order: Order) -> None:
        # Every status change starts from 'booked', so the UPDATE only matches while nobody has
        # closed the order yet. Two requests closing the same order cannot both win.
        order_updated = await self._session.execute(
            update(OrderModel)
            .where(OrderModel.id == order.id, OrderModel.status == OrderStatus.BOOKED.value)
            .values(status=order.status.value)
        )
        if order_updated.rowcount == 0:
            await self._session.rollback()
            if await self._session.get(OrderModel, order.id) is None:
                raise NotFoundError(f"Order {order.id} not found")
            raise ConflictError(f"Order {order.id} was changed by another request")

        for ticket in order.tickets:
            # A released seat is no longer linked to the order, so another order can take it.
            # order_id in WHERE: only touch seats that still belong to this order, never ones
            # that were released and booked again by somebody else.
            still_owned = ticket.status in (TicketStatus.BOOKED, TicketStatus.SOLD)
            await self._session.execute(
                update(TicketModel)
                .where(TicketModel.id == ticket.id, TicketModel.order_id == order.id)
                .values(status=ticket.status.value, order_id=order.id if still_owned else None)
            )
        await self._session.commit()
