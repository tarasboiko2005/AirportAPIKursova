from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from airport.domain.errors import ConflictError, InvalidValueError
from airport.domain.flights.entities import Flight, Ticket, TicketStatus, generate_seats

DEPARTURE = datetime(2027, 1, 10, 8, 0, tzinfo=UTC)


def make_flight(**overrides: object) -> Flight:
    values: dict[str, object] = {
        "flight_number": "PS101",
        "origin_id": 1,
        "destination_id": 2,
        "airplane_id": 1,
        "departure_time": DEPARTURE,
        "arrival_time": DEPARTURE + timedelta(hours=2),
        "price": Decimal("100.00"),
    }
    return Flight(**{**values, **overrides})


def make_ticket(status: TicketStatus = TicketStatus.AVAILABLE) -> Ticket:
    return Ticket(flight_id=1, seat="1A", price=Decimal("100.00"), status=status)


def test_flight_rejects_same_origin_and_destination() -> None:
    with pytest.raises(InvalidValueError):
        make_flight(destination_id=1)


def test_flight_rejects_arrival_before_departure() -> None:
    with pytest.raises(InvalidValueError):
        make_flight(arrival_time=DEPARTURE - timedelta(hours=1))


def test_flight_rejects_naive_datetime() -> None:
    with pytest.raises(InvalidValueError):
        make_flight(departure_time=datetime(2027, 1, 10, 8, 0))


def test_flight_converts_times_to_utc() -> None:
    kyiv = timezone(timedelta(hours=2))

    flight = make_flight(departure_time=datetime(2027, 1, 10, 10, 0, tzinfo=kyiv))

    assert flight.departure_time == DEPARTURE
    assert flight.departure_time.utcoffset() == timedelta(0)


def test_booking_an_available_seat() -> None:
    ticket = make_ticket()

    ticket.book()

    assert ticket.status == TicketStatus.BOOKED


@pytest.mark.parametrize("status", [TicketStatus.BOOKED, TicketStatus.SOLD])
def test_seat_cannot_be_booked_twice(status: TicketStatus) -> None:
    ticket = make_ticket(status)

    with pytest.raises(ConflictError):
        ticket.book()


def test_released_seat_becomes_available() -> None:
    ticket = make_ticket(TicketStatus.BOOKED)

    ticket.release()

    assert ticket.status == TicketStatus.AVAILABLE


def test_sold_seat_cannot_be_released() -> None:
    ticket = make_ticket(TicketStatus.SOLD)

    with pytest.raises(ConflictError):
        ticket.release()


def test_only_booked_seat_can_be_sold() -> None:
    booked = make_ticket(TicketStatus.BOOKED)
    booked.sell()
    assert booked.status == TicketStatus.SOLD

    with pytest.raises(ConflictError):
        make_ticket(TicketStatus.AVAILABLE).sell()


def test_generate_seats_uses_six_seats_per_row() -> None:
    seats = generate_seats(8)

    assert seats == ["1A", "1B", "1C", "1D", "1E", "1F", "2A", "2B"]
    assert len(set(generate_seats(186))) == 186
