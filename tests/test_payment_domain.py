from datetime import UTC, datetime
from decimal import Decimal

import pytest

from airport.domain.errors import ConflictError
from airport.domain.orders.payment import Payment, PaymentStatus


def make_payment(status: PaymentStatus = PaymentStatus.PENDING) -> Payment:
    return Payment(
        order_id=1,
        stripe_session_id="cs_test_1",
        amount=Decimal("100.00"),
        created_at=datetime(2027, 1, 1, tzinfo=UTC),
        status=status,
    )


def test_new_payment_is_pending() -> None:
    assert make_payment().status == PaymentStatus.PENDING


def test_pending_payment_can_be_paid() -> None:
    payment = make_payment()

    payment.mark_paid()

    assert payment.status == PaymentStatus.PAID


def test_paying_twice_is_harmless() -> None:
    payment = make_payment(PaymentStatus.PAID)

    payment.mark_paid()

    assert payment.status == PaymentStatus.PAID


def test_expired_session_cannot_be_paid() -> None:
    payment = make_payment(PaymentStatus.EXPIRED)

    with pytest.raises(ConflictError):
        payment.mark_paid()


def test_only_pending_payment_expires() -> None:
    pending = make_payment()
    paid = make_payment(PaymentStatus.PAID)

    pending.mark_expired()
    paid.mark_expired()

    assert pending.status == PaymentStatus.EXPIRED
    assert paid.status == PaymentStatus.PAID
