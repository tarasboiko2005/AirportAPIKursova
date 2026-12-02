from fastapi import APIRouter, status

from airport.api.dependencies import ApiKeyDep, PaymentServiceDep
from airport.api.schemas.payments import CheckoutIn, CheckoutOut, VerifyIn, VerifyOut

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/checkout-session", response_model=CheckoutOut, status_code=status.HTTP_201_CREATED)
async def create_checkout_session(
    body: CheckoutIn, api_key: ApiKeyDep, service: PaymentServiceDep
) -> CheckoutOut:
    checkout = await service.create_checkout(body.order_id, api_key.id)
    payment = checkout.payment
    return CheckoutOut(
        payment_id=payment.id,
        order_id=payment.order_id,
        session_id=payment.stripe_session_id,
        amount=payment.amount,
        status=payment.status,
        checkout_url=checkout.url,
    )


@router.post("/verify", response_model=VerifyOut)
async def verify_payment(
    body: VerifyIn, api_key: ApiKeyDep, service: PaymentServiceDep
) -> VerifyOut:
    """Ask Stripe for the session status (no webhook) and mark the order paid if it is."""
    result = await service.verify(body.session_id, api_key.id)
    return VerifyOut(
        session_id=result.payment.stripe_session_id,
        payment_status=result.payment.status,
        order=result.order,
    )
