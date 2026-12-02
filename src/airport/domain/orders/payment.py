from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from airport.domain.errors import ConflictError


class PaymentStatus(StrEnum):
    PENDING = "pending"  # the checkout session is open, nothing is paid yet
    PAID = "paid"
    EXPIRED = "expired"  # the customer never paid and Stripe closed the session


@dataclass
class Payment:
    order_id: int
    stripe_session_id: str
    amount: Decimal  # in dollars, same as the order total
    created_at: datetime
    status: PaymentStatus = PaymentStatus.PENDING
    id: int | None = None

    def mark_paid(self) -> None:
        if self.status == PaymentStatus.EXPIRED:
            raise ConflictError("This payment session has expired, start a new checkout")
        self.status = PaymentStatus.PAID

    def mark_expired(self) -> None:
        # A paid session never goes back: the money has already been taken.
        if self.status == PaymentStatus.PENDING:
            self.status = PaymentStatus.EXPIRED
