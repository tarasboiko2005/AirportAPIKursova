from datetime import UTC, datetime
from typing import Protocol

from airport.application.flights import TicketRepository
from airport.domain.errors import ConflictError, InvalidValueError, NotFoundError
from airport.domain.orders.entities import Order, OrderStatus


class OrderRepository(Protocol):
    async def add(self, order: Order) -> Order:
        """Save the order and claim its tickets atomically (raises ConflictError if one is gone)."""
        ...

    async def get(self, order_id: int) -> Order | None: ...

    async def list_for_client(self, api_key_id: int, limit: int, offset: int) -> list[Order]: ...

    async def list_overdue(self, now: datetime) -> list[Order]:
        """Orders that are still 'booked' but whose 15 minutes are over."""
        ...

    async def save(self, order: Order) -> None:
        """Persist the order status together with the status of its tickets.

        Raises ConflictError if the order is no longer 'booked' in the storage, i.e. another
        request has already closed it.
        """
        ...


class OrderService:
    def __init__(self, orders: OrderRepository, tickets: TicketRepository) -> None:
        self._orders = orders
        self._tickets = tickets

    async def _save(self, order: Order) -> None:
        await self._orders.save(order)
        if order.status in (OrderStatus.CANCELLED, OrderStatus.EXPIRED):
            # The seats went back on sale, so the answer must match what a fresh read returns.
            order.tickets = []

    async def _expire_if_overdue(self, order: Order) -> Order:
        # Lazy expiry: an order is closed the first time anybody looks at it after its deadline.
        if not order.expire(datetime.now(UTC)):
            return order
        try:
            await self._save(order)
        except ConflictError:
            # Another request closed it first (paid, cancelled or expired). Its result is the
            # truth now, so return the stored order instead of our stale copy.
            current = await self._orders.get(order.id)
            if current is None:
                raise NotFoundError(f"Order {order.id} not found") from None
            return current
        return order

    async def expire_overdue(self) -> int:
        """Close every overdue order and free its seats. Used by the background task."""
        now = datetime.now(UTC)
        closed = 0
        for order in await self._orders.list_overdue(now):
            order.expire(now)
            try:
                await self._save(order)
            except ConflictError:
                continue  # somebody else closed it between our read and our write
            closed += 1
        return closed

    async def create(self, api_key_id: int, ticket_ids: list[int]) -> Order:
        if len(set(ticket_ids)) != len(ticket_ids):
            raise InvalidValueError("The same ticket is listed twice")
        # Free seats of orders that just expired, otherwise they would still look taken.
        await self.expire_overdue()

        tickets = await self._tickets.get_many(ticket_ids)
        found = {ticket.id for ticket in tickets}
        missing = [ticket_id for ticket_id in ticket_ids if ticket_id not in found]
        if missing:
            raise NotFoundError(f"Tickets not found: {', '.join(map(str, missing))}")

        order = Order.book(api_key_id, tickets, datetime.now(UTC))
        return await self._orders.add(order)

    async def get(self, order_id: int, api_key_id: int) -> Order:
        order = await self._orders.get(order_id)
        # Someone else's order looks exactly like a missing one, so ids cannot be probed.
        if order is None or order.api_key_id != api_key_id:
            raise NotFoundError(f"Order {order_id} not found")
        return await self._expire_if_overdue(order)

    async def list_for_client(self, api_key_id: int, limit: int, offset: int) -> list[Order]:
        orders = await self._orders.list_for_client(api_key_id, limit, offset)
        return [await self._expire_if_overdue(order) for order in orders]

    async def cancel(self, order_id: int, api_key_id: int) -> Order:
        order = await self.get(order_id, api_key_id)  # also applies lazy expiry
        order.cancel()
        await self._save(order)
        return order

    async def pay(self, order_id: int, api_key_id: int) -> Order:
        order = await self.get(order_id, api_key_id)  # also applies lazy expiry
        order.pay(datetime.now(UTC))
        await self._save(order)
        return order
