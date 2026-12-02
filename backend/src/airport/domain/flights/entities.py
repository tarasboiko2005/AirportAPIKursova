from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from airport.domain.errors import ConflictError, InvalidValueError

SEATS_PER_ROW = 6
SEAT_LETTERS = "ABCDEF"


@dataclass
class Flight:
    flight_number: str
    origin_id: int
    destination_id: int
    airplane_id: int
    departure_time: datetime
    arrival_time: datetime
    price: Decimal  # price of one seat, in dollars
    id: int | None = None

    def __post_init__(self) -> None:
        if self.departure_time.tzinfo is None or self.arrival_time.tzinfo is None:
            raise InvalidValueError("Flight times must include a timezone")
        # Everything is stored and compared in UTC, so the same moment is always the same value.
        self.departure_time = self.departure_time.astimezone(UTC)
        self.arrival_time = self.arrival_time.astimezone(UTC)

        if self.origin_id == self.destination_id:
            raise InvalidValueError("Origin and destination airports must differ")
        if self.arrival_time <= self.departure_time:
            raise InvalidValueError("Arrival must be later than departure")
        if self.price <= 0:
            raise InvalidValueError("Price must be positive")


class TicketStatus(StrEnum):
    AVAILABLE = "available"
    BOOKED = "booked"
    SOLD = "sold"


@dataclass
class Ticket:
    flight_id: int
    seat: str  # e.g. "12A"
    price: Decimal
    status: TicketStatus = TicketStatus.AVAILABLE
    id: int | None = None

    def book(self) -> None:
        """Reserve the seat. This is the rule that stops one seat being sold twice."""
        if self.status != TicketStatus.AVAILABLE:
            raise ConflictError(f"Seat {self.seat} is already {self.status.value}")
        self.status = TicketStatus.BOOKED

    def release(self) -> None:
        """Give a booked seat back (order cancelled or expired). A sold seat stays sold."""
        if self.status != TicketStatus.BOOKED:
            raise ConflictError(
                f"Seat {self.seat} is {self.status.value}, only booked can be released"
            )
        self.status = TicketStatus.AVAILABLE

    def sell(self) -> None:
        """Mark a booked seat as paid."""
        if self.status != TicketStatus.BOOKED:
            raise ConflictError(f"Seat {self.seat} is {self.status.value}, only booked can be sold")
        self.status = TicketStatus.SOLD


def generate_seats(seats_count: int) -> list[str]:
    """Seat labels for a plane: 6 per row, "1A".."1F", "2A"... up to seats_count."""
    return [
        f"{index // SEATS_PER_ROW + 1}{SEAT_LETTERS[index % SEATS_PER_ROW]}"
        for index in range(seats_count)
    ]
