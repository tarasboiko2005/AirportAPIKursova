from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from airport.api.dependencies import get_payment_gateway
from airport.config import get_settings
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.models import OrderModel
from tests.fakes import FakeGateway
from tests.helpers import build_world, flight_body, post_ok


async def booked_order(client: AsyncClient) -> dict:
    """A booked order of two seats, 100.00 each."""
    world = await build_world(client, seats_count=6)
    flight = await post_ok(client, "/flights", flight_body(world, price="100.00"))
    tickets = (await client.get(f"/flights/{flight['id']}/tickets")).json()
    ticket_ids = [tickets[0]["id"], tickets[1]["id"]]
    return (await client.post("/orders", json={"ticket_ids": ticket_ids})).json()


async def checkout(client: AsyncClient, order_id: int, **kwargs: object):
    return await client.post("/payments/checkout-session", json={"order_id": order_id}, **kwargs)


async def verify(client: AsyncClient, session_id: str, **kwargs: object):
    return await client.post("/payments/verify", json={"session_id": session_id}, **kwargs)


async def seat_statuses(client: AsyncClient, flight_id: int) -> set[str]:
    tickets = (await client.get(f"/flights/{flight_id}/tickets")).json()
    return {t["status"] for t in tickets}


async def make_overdue(session: AsyncSession, order_id: int) -> None:
    past = datetime.now(UTC) - timedelta(minutes=1)
    query = update(OrderModel).where(OrderModel.id == order_id).values(expires_at=past)
    await session.execute(query)
    await session.commit()


async def test_checkout_session_is_created_for_a_booked_order(
    auth_client: AsyncClient, gateway: FakeGateway
) -> None:
    order = await booked_order(auth_client)

    response = await checkout(auth_client, order["id"])

    assert response.status_code == 201
    body = response.json()
    assert body["order_id"] == order["id"]
    assert body["status"] == "pending"
    assert Decimal(body["amount"]) == Decimal("200.00")
    assert body["checkout_url"] == f"https://stripe.test/pay/{body['session_id']}"
    assert gateway.sessions[body["session_id"]].amount == Decimal("200.00")


async def test_verify_before_payment_keeps_order_booked(auth_client: AsyncClient) -> None:
    order = await booked_order(auth_client)
    session_id = (await checkout(auth_client, order["id"])).json()["session_id"]

    response = await verify(auth_client, session_id)

    assert response.status_code == 200
    assert response.json()["payment_status"] == "pending"
    assert response.json()["order"]["status"] == "booked"


async def test_verify_after_payment_marks_order_paid_and_seats_sold(
    auth_client: AsyncClient, gateway: FakeGateway
) -> None:
    order = await booked_order(auth_client)
    session_id = (await checkout(auth_client, order["id"])).json()["session_id"]
    gateway.sessions[session_id].paid = True

    response = await verify(auth_client, session_id)

    assert response.status_code == 200
    body = response.json()
    assert body["payment_status"] == "paid"
    assert body["order"]["status"] == "paid"
    assert {t["status"] for t in body["order"]["tickets"]} == {"sold"}
    flight_id = body["order"]["tickets"][0]["flight_id"]
    assert "sold" in await seat_statuses(auth_client, flight_id)
    # A paid order cannot be cancelled any more.
    assert (await auth_client.delete(f"/orders/{order['id']}")).status_code == 409


async def test_verify_twice_is_harmless(auth_client: AsyncClient, gateway: FakeGateway) -> None:
    order = await booked_order(auth_client)
    session_id = (await checkout(auth_client, order["id"])).json()["session_id"]
    gateway.sessions[session_id].paid = True

    first = await verify(auth_client, session_id)
    second = await verify(auth_client, session_id)

    assert first.status_code == second.status_code == 200
    assert second.json()["order"]["status"] == "paid"


async def test_paid_order_cannot_get_a_new_checkout(
    auth_client: AsyncClient, gateway: FakeGateway
) -> None:
    order = await booked_order(auth_client)
    session_id = (await checkout(auth_client, order["id"])).json()["session_id"]
    gateway.sessions[session_id].paid = True
    await verify(auth_client, session_id)

    assert (await checkout(auth_client, order["id"])).status_code == 409


async def test_expired_stripe_session_leaves_order_booked(
    auth_client: AsyncClient, gateway: FakeGateway
) -> None:
    order = await booked_order(auth_client)
    session_id = (await checkout(auth_client, order["id"])).json()["session_id"]
    gateway.sessions[session_id].expired = True

    response = await verify(auth_client, session_id)

    assert response.json()["payment_status"] == "expired"
    assert response.json()["order"]["status"] == "booked"


async def test_payment_after_the_order_expired_is_refused(
    auth_client: AsyncClient, gateway: FakeGateway, session: AsyncSession
) -> None:
    order = await booked_order(auth_client)
    session_id = (await checkout(auth_client, order["id"])).json()["session_id"]
    gateway.sessions[session_id].paid = True
    await make_overdue(session, order["id"])

    response = await verify(auth_client, session_id)

    assert response.status_code == 409
    flight_id = order["tickets"][0]["flight_id"]
    assert await seat_statuses(auth_client, flight_id) == {"available"}


async def test_checkout_is_refused_for_a_cancelled_order(auth_client: AsyncClient) -> None:
    order = await booked_order(auth_client)
    await auth_client.delete(f"/orders/{order['id']}")

    assert (await checkout(auth_client, order["id"])).status_code == 409


async def test_checkout_is_refused_for_an_expired_order(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    order = await booked_order(auth_client)
    await make_overdue(session, order["id"])

    assert (await checkout(auth_client, order["id"])).status_code == 409


async def test_other_clients_cannot_pay_or_verify(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    order = await booked_order(auth_client)
    session_id = (await checkout(auth_client, order["id"])).json()["session_id"]
    _, other_key = await SqlApiClientRepository(session).create("other-client")
    other = {"headers": {"X-API-Key": other_key}}

    assert (await checkout(auth_client, order["id"], **other)).status_code == 404
    assert (await verify(auth_client, session_id, **other)).status_code == 404


async def test_unknown_order_and_session_return_404(auth_client: AsyncClient) -> None:
    assert (await checkout(auth_client, 9999)).status_code == 404
    assert (await verify(auth_client, "cs_test_unknown")).status_code == 404


async def test_provider_outage_returns_503(auth_client: AsyncClient, gateway: FakeGateway) -> None:
    order = await booked_order(auth_client)
    gateway.is_down = True

    response = await checkout(auth_client, order["id"])

    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"]


async def test_missing_stripe_key_returns_503(
    auth_client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = await booked_order(auth_client)
    # Use the real dependency, with no key configured.
    del app.dependency_overrides[get_payment_gateway]
    monkeypatch.setenv("STRIPE_SECRET_KEY", "")
    get_settings.cache_clear()

    try:
        response = await checkout(auth_client, order["id"])
    finally:
        get_settings.cache_clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "Payments are not configured"}


async def test_payment_endpoints_require_a_key(client: AsyncClient) -> None:
    checkout_response = await client.post("/payments/checkout-session", json={"order_id": 1})
    verify_response = await client.post("/payments/verify", json={"session_id": "x"})

    assert checkout_response.status_code == 401
    assert verify_response.status_code == 401
