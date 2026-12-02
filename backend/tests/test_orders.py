from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from airport.application.orders import OrderService
from airport.domain.errors import ConflictError, NotFoundError
from airport.domain.orders.entities import Order, OrderStatus
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.models import OrderModel, TicketModel
from airport.infrastructure.repositories.flights import SqlTicketRepository
from airport.infrastructure.repositories.orders import SqlOrderRepository
from tests.helpers import build_world, flight_body, post_ok


async def create_flight_with_tickets(client: AsyncClient, seats_count: int = 6) -> list[dict]:
    world = await build_world(client, seats_count=seats_count)
    flight = await post_ok(client, "/flights", flight_body(world, price="100.00"))
    return (await client.get(f"/flights/{flight['id']}/tickets")).json()


async def book(client: AsyncClient, ticket_ids: list[int], **kwargs: object):
    return await client.post("/orders", json={"ticket_ids": ticket_ids}, **kwargs)


async def seat_statuses(client: AsyncClient, flight_id: int) -> dict[str, str]:
    tickets = (await client.get(f"/flights/{flight_id}/tickets")).json()
    return {t["seat"]: t["status"] for t in tickets}


async def expire_in_database(session: AsyncSession, order_id: int) -> None:
    """Pretend the 15 minutes are over by moving the deadline into the past."""
    past = datetime.now(UTC) - timedelta(minutes=1)
    await session.execute(
        update(OrderModel).where(OrderModel.id == order_id).values(expires_at=past)
    )
    await session.commit()


async def test_booking_creates_order_with_15_minute_deadline(auth_client: AsyncClient) -> None:
    tickets = await create_flight_with_tickets(auth_client)

    response = await book(auth_client, [tickets[0]["id"], tickets[1]["id"]])

    assert response.status_code == 201
    order = response.json()
    assert order["status"] == "booked"
    assert Decimal(order["total_price"]) == Decimal("200.00")
    assert {t["status"] for t in order["tickets"]} == {"booked"}
    created = datetime.fromisoformat(order["created_at"])
    expires = datetime.fromisoformat(order["expires_at"])
    assert expires - created == timedelta(minutes=15)
    statuses = await seat_statuses(auth_client, tickets[0]["flight_id"])
    assert statuses["1A"] == "booked" and statuses["1B"] == "booked"
    assert statuses["1C"] == "available"


async def test_booked_seat_cannot_be_booked_again(auth_client: AsyncClient) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    await book(auth_client, [tickets[0]["id"]])

    response = await book(auth_client, [tickets[0]["id"], tickets[1]["id"]])

    assert response.status_code == 409
    # All or nothing: the free seat of the failed order must stay free.
    statuses = await seat_statuses(auth_client, tickets[0]["flight_id"])
    assert statuses["1B"] == "available"


async def test_unknown_ticket_returns_404(auth_client: AsyncClient) -> None:
    assert (await book(auth_client, [9999])).status_code == 404


async def test_invalid_order_bodies_return_422(auth_client: AsyncClient) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    same_twice = [tickets[0]["id"], tickets[0]["id"]]

    assert (await book(auth_client, same_twice)).status_code == 422
    assert (await book(auth_client, [])).status_code == 422


async def test_each_client_sees_only_its_own_orders(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()
    _, other_key = await SqlApiClientRepository(session).create("other-client")
    other = {"headers": {"X-API-Key": other_key}}

    assert [o["id"] for o in (await auth_client.get("/orders")).json()] == [order["id"]]
    assert (await auth_client.get("/orders", **other)).json() == []
    assert (await auth_client.get(f"/orders/{order['id']}", **other)).status_code == 404
    assert (await auth_client.delete(f"/orders/{order['id']}", **other)).status_code == 404
    assert (await auth_client.get(f"/orders/{order['id']}")).status_code == 200


async def test_cancel_frees_seats_for_a_new_order(auth_client: AsyncClient) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()

    response = await auth_client.delete(f"/orders/{order['id']}")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert response.json()["tickets"] == []
    assert Decimal(response.json()["total_price"]) == Decimal("100.00")
    assert (await seat_statuses(auth_client, tickets[0]["flight_id"]))["1A"] == "available"
    assert (await book(auth_client, [tickets[0]["id"]])).status_code == 201


async def test_order_cannot_be_cancelled_twice(auth_client: AsyncClient) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()
    await auth_client.delete(f"/orders/{order['id']}")

    assert (await auth_client.delete(f"/orders/{order['id']}")).status_code == 409


async def test_reading_an_overdue_order_expires_it(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()
    await expire_in_database(session, order["id"])

    response = await auth_client.get(f"/orders/{order['id']}")

    assert response.json()["status"] == "expired"
    assert (await seat_statuses(auth_client, tickets[0]["flight_id"]))["1A"] == "available"
    assert (await auth_client.delete(f"/orders/{order['id']}")).status_code == 409


async def test_background_sweep_frees_seats_nobody_asked_about(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()
    await expire_in_database(session, order["id"])

    service = OrderService(SqlOrderRepository(session), SqlTicketRepository(session))
    closed = await service.expire_overdue()

    assert closed == 1
    assert (await seat_statuses(auth_client, tickets[0]["flight_id"]))["1A"] == "available"
    assert await service.expire_overdue() == 0


async def test_new_order_can_take_seats_of_an_overdue_one(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()
    await expire_in_database(session, order["id"])

    # Nobody has swept or read the old order, yet its seat can be booked right away.
    assert (await book(auth_client, [tickets[0]["id"]])).status_code == 201


async def test_seat_taken_between_check_and_save_gives_conflict(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    """The race the domain check cannot see: another client books the seat after we read it."""
    tickets = await create_flight_with_tickets(auth_client)
    ticket_id = tickets[0]["id"]
    client_key, _ = await SqlApiClientRepository(session).create("racer")

    loaded = await SqlTicketRepository(session).get_many([ticket_id])
    order = Order.book(client_key.id, loaded, datetime.now(UTC))  # looks fine at this moment
    await session.execute(
        update(TicketModel).where(TicketModel.id == ticket_id).values(status="booked")
    )
    await session.commit()  # the rival got there first

    with pytest.raises(ConflictError):
        await SqlOrderRepository(session).add(order)

    assert await session.scalar(select(func.count(OrderModel.id))) == 0


async def test_orders_require_a_key(client: AsyncClient) -> None:
    assert (await client.get("/orders")).status_code == 401
    assert (await client.post("/orders", json={"ticket_ids": [1]})).status_code == 401
    assert (await client.get("/orders/1")).status_code == 401
    assert (await client.delete("/orders/1")).status_code == 401


async def test_stale_close_does_not_overwrite_a_newer_booking(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    """Two closers race: one copy of order A was read while it was still 'booked', but by the
    time it is saved, A was cancelled and the same seat is booked by order B."""
    tickets = await create_flight_with_tickets(auth_client)
    ticket_id = tickets[0]["id"]
    order_a = (await book(auth_client, [ticket_id])).json()
    repository = SqlOrderRepository(session)

    stale_a = await repository.get(order_a["id"])
    assert stale_a is not None
    stale_a.expire(datetime.now(UTC) + timedelta(minutes=20))  # the sweep decides A is overdue

    assert (await auth_client.delete(f"/orders/{order_a['id']}")).status_code == 200
    order_b = (await book(auth_client, [ticket_id])).json()  # same seat, new owner

    with pytest.raises(ConflictError):
        await repository.save(stale_a)

    seat = (
        await session.execute(
            select(TicketModel.status, TicketModel.order_id).where(TicketModel.id == ticket_id)
        )
    ).one()
    assert seat == ("booked", order_b["id"])
    status_a = await session.scalar(select(OrderModel.status).where(OrderModel.id == order_a["id"]))
    assert status_a == "cancelled"


async def test_saving_a_missing_order_is_not_found(session: AsyncSession) -> None:
    ghost = Order(
        id=999,
        api_key_id=1,
        tickets=[],
        total_price=Decimal("0"),
        created_at=datetime.now(UTC),
        expires_at=datetime.now(UTC),
        status=OrderStatus.CANCELLED,
    )

    with pytest.raises(NotFoundError):
        await SqlOrderRepository(session).save(ghost)


class ConflictingOrders:
    """Order storage where somebody else always closes the order before we can save."""

    def __init__(self, stored: Order, overdue: list[Order]) -> None:
        self._stored = stored
        self._overdue = overdue

    async def get(self, order_id: int) -> Order | None:
        return self._stored

    async def list_overdue(self, now: datetime) -> list[Order]:
        return self._overdue

    async def save(self, order: Order) -> None:
        raise ConflictError("closed by another request")


def make_order(status: OrderStatus, order_id: int = 1) -> Order:
    past = datetime.now(UTC) - timedelta(minutes=30)
    return Order(
        id=order_id,
        api_key_id=7,
        tickets=[],
        total_price=Decimal("0"),
        created_at=past,
        expires_at=past + timedelta(minutes=15),
        status=status,
    )


async def test_lazy_expiry_returns_the_stored_order_when_someone_closed_it_first() -> None:
    paid_meanwhile = make_order(OrderStatus.PAID)
    storage = ConflictingOrders(stored=paid_meanwhile, overdue=[])
    service = OrderService(storage, tickets=None)  # type: ignore[arg-type]

    # The copy we loaded looks overdue, but the stored order is already paid: that one wins.
    stale = make_order(OrderStatus.BOOKED)
    assert await service._expire_if_overdue(stale) is paid_meanwhile


async def test_sweep_skips_orders_closed_by_someone_else() -> None:
    storage = ConflictingOrders(
        stored=make_order(OrderStatus.PAID), overdue=[make_order(OrderStatus.BOOKED)]
    )
    service = OrderService(storage, tickets=None)  # type: ignore[arg-type]

    assert await service.expire_overdue() == 0


async def seat_state(session: AsyncSession, ticket_id: int) -> tuple[str, int | None]:
    row = (
        await session.execute(
            select(TicketModel.status, TicketModel.order_id).where(TicketModel.id == ticket_id)
        )
    ).one()
    return row[0], row[1]


async def load_two_copies(
    auth_client: AsyncClient, session: AsyncSession
) -> tuple[int, int, Order, Order]:
    """Two requests read the same 'booked' order before either of them has saved."""
    tickets = await create_flight_with_tickets(auth_client)
    order = (await book(auth_client, [tickets[0]["id"]])).json()
    repository = SqlOrderRepository(session)
    first = await repository.get(order["id"])
    second = await repository.get(order["id"])
    assert first is not None and second is not None
    return tickets[0]["id"], order["id"], first, second


async def test_pay_after_a_concurrent_cancel_is_rejected(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    ticket_id, order_id, cancelling, paying = await load_two_copies(auth_client, session)
    repository = SqlOrderRepository(session)

    cancelling.cancel()
    await repository.save(cancelling)
    paying.pay(datetime.now(UTC))  # decided on the old data: the order still looked 'booked'

    with pytest.raises(ConflictError):
        await repository.save(paying)

    assert await seat_state(session, ticket_id) == ("available", None)  # not sold
    status = await session.scalar(select(OrderModel.status).where(OrderModel.id == order_id))
    assert status == "cancelled"


async def test_cancel_after_a_concurrent_pay_is_rejected(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    ticket_id, order_id, cancelling, paying = await load_two_copies(auth_client, session)
    repository = SqlOrderRepository(session)

    paying.pay(datetime.now(UTC))
    await repository.save(paying)
    cancelling.cancel()

    with pytest.raises(ConflictError):
        await repository.save(cancelling)

    assert await seat_state(session, ticket_id) == ("sold", order_id)  # still paid for
    status = await session.scalar(select(OrderModel.status).where(OrderModel.id == order_id))
    assert status == "paid"
