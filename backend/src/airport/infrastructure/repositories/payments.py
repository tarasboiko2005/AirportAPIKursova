from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from airport.domain.errors import NotFoundError
from airport.domain.orders.payment import Payment, PaymentStatus
from airport.infrastructure.db.models import PaymentModel
from airport.infrastructure.repositories.common import as_utc, commit_or_raise_conflict


def _to_payment(model: PaymentModel) -> Payment:
    return Payment(
        id=model.id,
        order_id=model.order_id,
        stripe_session_id=model.stripe_session_id,
        amount=model.amount,
        created_at=as_utc(model.created_at),
        status=PaymentStatus(model.status),
    )


class SqlPaymentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, payment: Payment) -> Payment:
        model = PaymentModel(
            order_id=payment.order_id,
            stripe_session_id=payment.stripe_session_id,
            amount=payment.amount,
            status=payment.status.value,
            created_at=payment.created_at,
        )
        self._session.add(model)
        await commit_or_raise_conflict(self._session, "This payment session already exists")
        payment.id = model.id
        return payment

    async def get_by_session(self, session_id: str) -> Payment | None:
        query = select(PaymentModel).where(PaymentModel.stripe_session_id == session_id)
        model = await self._session.scalar(query)
        return _to_payment(model) if model else None

    async def save(self, payment: Payment) -> None:
        result = await self._session.execute(
            update(PaymentModel)
            .where(PaymentModel.id == payment.id)
            .values(status=payment.status.value)
        )
        if result.rowcount == 0:
            raise NotFoundError(f"Payment {payment.id} not found")
        await self._session.commit()
