from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from airport.domain.errors import ConflictError, InvalidValueError
from airport.domain.flights.entities import Ticket, TicketStatus
from airport.domain.orders.entities import Order, OrderStatus

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)


def make_tickets(count: int = 2) -> list[Ticket]:
    return [Ticket(flight_id=1, seat=f"{i}A", price=Decimal("50.00")) for i in range(1, count + 1)]


def test_booking_reserves_tickets_for_15_minutes() -> None:
    tickets = make_tickets(2)

    order = Order.book(api_key_id=1, tickets=tickets, now=NOW)

    assert order.status == OrderStatus.BOOKED
    assert order.expires_at == NOW + timedelta(minutes=15)
    assert order.total_price == Decimal("100.00")
    assert {t.status for t in tickets} == {TicketStatus.BOOKED}


def test_order_needs_at_least_one_ticket() -> None:
    with pytest.raises(InvalidValueError):
        Order.book(api_key_id=1, tickets=[], now=NOW)


def test_nothing_is_booked_if_one_seat_is_taken() -> None:
    tickets = make_tickets(2)
    tickets[1].status = TicketStatus.SOLD

    with pytest.raises(ConflictError):
        Order.book(api_key_id=1, tickets=tickets, now=NOW)

    assert tickets[0].status == TicketStatus.AVAILABLE


def test_cancel_releases_tickets() -> None:
    tickets = make_tickets()
    order = Order.book(1, tickets, NOW)

    order.cancel()

    assert order.status == OrderStatus.CANCELLED
    assert {t.status for t in tickets} == {TicketStatus.AVAILABLE}


def test_cancelled_order_cannot_be_cancelled_again() -> None:
    order = Order.book(1, make_tickets(), NOW)
    order.cancel()

    with pytest.raises(ConflictError):
        order.cancel()


def test_pay_sells_tickets() -> None:
    tickets = make_tickets()
    order = Order.book(1, tickets, NOW)

    order.pay(NOW + timedelta(minutes=5))

    assert order.status == OrderStatus.PAID
    assert {t.status for t in tickets} == {TicketStatus.SOLD}


def test_expired_order_cannot_be_paid() -> None:
    order = Order.book(1, make_tickets(), NOW)

    with pytest.raises(ConflictError):
        order.pay(NOW + timedelta(minutes=15))


def test_paid_order_cannot_be_cancelled() -> None:
    order = Order.book(1, make_tickets(), NOW)
    order.pay(NOW)

    with pytest.raises(ConflictError):
        order.cancel()


def test_expire_releases_tickets_only_after_the_deadline() -> None:
    tickets = make_tickets()
    order = Order.book(1, tickets, NOW)

    assert order.expire(NOW + timedelta(minutes=14)) is False
    assert order.status == OrderStatus.BOOKED

    assert order.expire(NOW + timedelta(minutes=15)) is True
    assert order.status == OrderStatus.EXPIRED
    assert {t.status for t in tickets} == {TicketStatus.AVAILABLE}


def test_paid_order_never_expires() -> None:
    order = Order.book(1, make_tickets(), NOW)
    order.pay(NOW)

    assert order.expire(NOW + timedelta(hours=1)) is False
    assert order.status == OrderStatus.PAID
