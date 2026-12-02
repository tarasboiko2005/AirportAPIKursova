from decimal import Decimal
from urllib.parse import parse_qs

import httpx
import pytest

from airport.domain.errors import ServiceUnavailableError
from airport.infrastructure.stripe_gateway import StripeGateway

KEY = "sk_test_unit"


def make_gateway(handler) -> StripeGateway:
    return StripeGateway(
        KEY,
        "https://shop.test/ok?s={CHECKOUT_SESSION_ID}",
        "https://shop.test/cancel",
        transport=httpx.MockTransport(handler),
    )


async def test_checkout_session_request_has_the_amount_in_cents() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["form"] = parse_qs(request.content.decode())
        return httpx.Response(200, json={"id": "cs_test_1", "url": "https://stripe.test/pay"})

    session = await make_gateway(handler).create_checkout_session(7, Decimal("120.50"), "Tickets")

    assert session.id == "cs_test_1"
    assert session.url == "https://stripe.test/pay"
    assert seen["url"] == "https://api.stripe.com/v1/checkout/sessions"
    assert seen["auth"] == f"Bearer {KEY}"
    form = seen["form"]
    assert form["line_items[0][price_data][unit_amount]"] == ["12050"]
    assert form["line_items[0][price_data][currency]"] == ["usd"]
    assert form["client_reference_id"] == ["7"]
    assert form["success_url"] == ["https://shop.test/ok?s={CHECKOUT_SESSION_ID}"]


@pytest.mark.parametrize(
    ("payload", "paid", "expired"),
    [
        ({"payment_status": "paid", "status": "complete"}, True, False),
        ({"payment_status": "unpaid", "status": "open"}, False, False),
        ({"payment_status": "unpaid", "status": "expired"}, False, True),
    ],
)
async def test_session_state_is_read_from_stripe(payload: dict, paid: bool, expired: bool) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/checkout/sessions/cs_test_1"
        return httpx.Response(200, json=payload)

    state = await make_gateway(handler).get_session_state("cs_test_1")

    assert (state.paid, state.expired) == (paid, expired)


async def test_stripe_error_becomes_service_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid API Key provided"}})

    with pytest.raises(ServiceUnavailableError) as error:
        await make_gateway(handler).get_session_state("cs_test_1")

    assert KEY not in str(error.value)


async def test_network_failure_becomes_service_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout")

    with pytest.raises(ServiceUnavailableError):
        await make_gateway(handler).create_checkout_session(1, Decimal("10"), "x")
