from decimal import Decimal

from pydantic import BaseModel, Field

from airport.api.schemas.orders import OrderOut
from airport.domain.orders.payment import PaymentStatus


class CheckoutIn(BaseModel):
    order_id: int


class CheckoutOut(BaseModel):
    payment_id: int
    order_id: int
    session_id: str
    amount: Decimal
    status: PaymentStatus
    # Open this address in a browser to pay (test card 4242 4242 4242 4242).
    checkout_url: str


class VerifyIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=255)


class VerifyOut(BaseModel):
    session_id: str
    payment_status: PaymentStatus
    order: OrderOut
