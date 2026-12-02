from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol

from airport.application.orders import OrderService
from airport.domain.errors import ConflictError, NotFoundError
from airport.domain.orders.entities import Order, OrderStatus
from airport.domain.orders.payment import Payment, PaymentStatus


@dataclass
class CheckoutSession:
    id: str
    url: str  # the Stripe page where the customer enters the card


@dataclass
class CheckoutSessionState:
    paid: bool
    expired: bool


class PaymentGateway(Protocol):
    async def create_checkout_session(
        self, order_id: int, amount: Decimal, description: str
    ) -> CheckoutSession: ...

    async def get_session_state(self, session_id: str) -> CheckoutSessionState:
        """Ask the payment provider directly (we have no webhook)."""
        ...


class PaymentRepository(Protocol):
    async def add(self, payment: Payment) -> Payment: ...

    async def get_by_session(self, session_id: str) -> Payment | None: ...

    async def save(self, payment: Payment) -> None: ...


@dataclass
class Checkout:
    payment: Payment
    url: str


@dataclass
class PaymentResult:
    payment: Payment
    order: Order


class PaymentService:
    def __init__(
        self, payments: PaymentRepository, orders: OrderService, gateway: PaymentGateway
    ) -> None:
        self._payments = payments
        self._orders = orders
        self._gateway = gateway

    async def create_checkout(self, order_id: int, api_key_id: int) -> Checkout:
        order = await self._orders.get(order_id, api_key_id)  # ownership and lazy expiry
        if order.status != OrderStatus.BOOKED:
            raise ConflictError(f"Order is {order.status.value}, it cannot be paid")

        session = await self._gateway.create_checkout_session(
            order.id, order.total_price, f"Airport tickets, order #{order.id}"
        )
        payment = Payment(
            order_id=order.id,
            stripe_session_id=session.id,
            amount=order.total_price,
            created_at=datetime.now(UTC),
        )
        return Checkout(await self._payments.add(payment), session.url)

    async def verify(self, session_id: str, api_key_id: int) -> PaymentResult:
        payment = await self._payments.get_by_session(session_id)
        if payment is None:
            raise NotFoundError("Payment session not found")
        # Raises 404 if the order belongs to another client.
        order = await self._orders.get(payment.order_id, api_key_id)

        # Calling verify again after success changes nothing.
        if payment.status == PaymentStatus.PAID:
            return PaymentResult(payment, order)

        state = await self._gateway.get_session_state(session_id)
        if state.paid:
            if order.status != OrderStatus.PAID:
                # Raises 409 if the order has expired or was cancelled meanwhile.
                order = await self._orders.pay(order.id, api_key_id)
            payment.mark_paid()
        elif state.expired:
            payment.mark_expired()
        await self._payments.save(payment)
        return PaymentResult(payment, order)
