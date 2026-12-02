from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from airport.domain.errors import ConflictError, InvalidValueError
from airport.domain.flights.entities import Ticket, TicketStatus

BOOKING_MINUTES = 15


class OrderStatus(StrEnum):
    BOOKED = "booked"
    PAID = "paid"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


@dataclass
class Order:
    api_key_id: int  # the client that owns the order (there are no user accounts)
    tickets: list[Ticket]
    total_price: Decimal
    created_at: datetime
    expires_at: datetime
    status: OrderStatus = OrderStatus.BOOKED
    id: int | None = None

    @classmethod
    def book(cls, api_key_id: int, tickets: list[Ticket], now: datetime) -> "Order":
        """Reserve the tickets for 15 minutes. Nothing is booked unless every seat is free."""
        if not tickets:
            raise InvalidValueError("An order needs at least one ticket")
        taken = [ticket.seat for ticket in tickets if ticket.status != TicketStatus.AVAILABLE]
        if taken:
            raise ConflictError(f"Seats already taken: {', '.join(taken)}")
        for ticket in tickets:
            ticket.book()
        return cls(
            api_key_id=api_key_id,
            tickets=tickets,
            total_price=sum((ticket.price for ticket in tickets), Decimal(0)),
            created_at=now,
            expires_at=now + timedelta(minutes=BOOKING_MINUTES),
        )

    def _require_booked(self, action: str) -> None:
        if self.status != OrderStatus.BOOKED:
            raise ConflictError(f"Order is {self.status.value}, it cannot be {action}")

    def pay(self, now: datetime) -> None:
        self._require_booked("paid")
        if now >= self.expires_at:
            raise ConflictError("Order has expired, it cannot be paid")
        for ticket in self.tickets:
            ticket.sell()
        self.status = OrderStatus.PAID

    def cancel(self) -> None:
        self._require_booked("cancelled")
        for ticket in self.tickets:
            ticket.release()
        self.status = OrderStatus.CANCELLED

    def expire(self, now: datetime) -> bool:
        """Close the order if its time is up. Returns True when something changed."""
        if self.status != OrderStatus.BOOKED or now < self.expires_at:
            return False
        for ticket in self.tickets:
            ticket.release()
        self.status = OrderStatus.EXPIRED
        return True
