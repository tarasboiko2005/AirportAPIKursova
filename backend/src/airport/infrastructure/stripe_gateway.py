import logging
from decimal import Decimal
from typing import Any

import httpx

from airport.application.payments import CheckoutSession, CheckoutSessionState
from airport.domain.errors import ServiceUnavailableError

logger = logging.getLogger(__name__)

STRIPE_API = "https://api.stripe.com/v1"
TIMEOUT_SECONDS = 10


class StripeGateway:
    """Talks to the Stripe REST API with plain HTTP, so there is no SDK to learn or explain."""

    def __init__(
        self,
        secret_key: str,
        success_url: str,
        cancel_url: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._secret_key = secret_key
        self._success_url = success_url
        self._cancel_url = cancel_url
        self._transport = transport  # tests pass a fake transport here, nothing reaches Stripe

    async def _request(self, method: str, path: str, data: dict[str, str] | None = None) -> Any:
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=TIMEOUT_SECONDS
            ) as client:
                response = await client.request(
                    method,
                    f"{STRIPE_API}{path}",
                    data=data,
                    headers={"Authorization": f"Bearer {self._secret_key}"},
                )
        except httpx.HTTPError as exc:
            logger.warning("Stripe is unreachable: %s", type(exc).__name__)
            raise ServiceUnavailableError("Payment provider is unavailable") from exc

        if response.status_code >= 400:
            # Stripe explains the problem in error.message; the key itself is never logged.
            message = response.json().get("error", {}).get("message", "unknown error")
            logger.warning("Stripe returned %s: %s", response.status_code, message)
            raise ServiceUnavailableError("Payment provider rejected the request")
        return response.json()

    async def create_checkout_session(
        self, order_id: int, amount: Decimal, description: str
    ) -> CheckoutSession:
        # Stripe wants the amount in the smallest unit (cents), as a whole number.
        cents = int((amount * 100).to_integral_value())
        body = await self._request(
            "POST",
            "/checkout/sessions",
            data={
                "mode": "payment",
                "success_url": self._success_url,
                "cancel_url": self._cancel_url,
                "client_reference_id": str(order_id),
                "line_items[0][quantity]": "1",
                "line_items[0][price_data][currency]": "usd",
                "line_items[0][price_data][unit_amount]": str(cents),
                "line_items[0][price_data][product_data][name]": description,
            },
        )
        return CheckoutSession(id=body["id"], url=body["url"])

    async def get_session_state(self, session_id: str) -> CheckoutSessionState:
        body = await self._request("GET", f"/checkout/sessions/{session_id}")
        return CheckoutSessionState(
            paid=body["payment_status"] in ("paid", "no_payment_required"),
            expired=body["status"] == "expired",
        )
