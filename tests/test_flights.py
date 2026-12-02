from datetime import UTC, datetime, timedelta
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from airport.infrastructure.db.models import TicketModel

DEPARTURE = datetime(2027, 1, 10, 8, 0, tzinfo=UTC)


async def post_ok(client: AsyncClient, path: str, body: dict) -> dict:
    response = await client.post(path, json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def build_world(client: AsyncClient, seats_count: int = 8) -> dict[str, int]:
    """Two airports, one airline and one airplane: the minimum needed for a flight."""
    country = await post_ok(client, "/countries", {"name": "Ukraine", "code": "UA"})
    kyiv = await post_ok(
        client,
        "/airports",
        {
            "name": "Boryspil",
            "iata_code": "KBP",
            "city": "Kyiv",
            "country_id": country["id"],
            "latitude": 50.3,
            "longitude": 30.9,
        },
    )
    lviv = await post_ok(
        client,
        "/airports",
        {
            "name": "Lviv",
            "iata_code": "LWO",
            "city": "Lviv",
            "country_id": country["id"],
            "latitude": 49.8,
            "longitude": 23.9,
        },
    )
    airline = await post_ok(client, "/airlines", {"name": "UIA", "iata_code": "PS"})
    airplane = await post_ok(
        client,
        "/airplanes",
        {
            "registration": "UR-AAA",
            "model": "Boeing 737",
            "airline_id": airline["id"],
            "seats_count": seats_count,
        },
    )
    return {
        "kbp": kyiv["id"],
        "lwo": lviv["id"],
        "airline": airline["id"],
        "airplane": airplane["id"],
    }


def flight_body(world: dict[str, int], **overrides: object) -> dict:
    body = {
        "flight_number": "PS101",
        "origin_id": world["kbp"],
        "destination_id": world["lwo"],
        "airplane_id": world["airplane"],
        "departure_time": DEPARTURE.isoformat(),
        "arrival_time": (DEPARTURE + timedelta(hours=1)).isoformat(),
        "price": "120.50",
    }
    return {**body, **overrides}


async def test_create_flight_generates_available_tickets(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client, seats_count=8)

    flight = await post_ok(auth_client, "/flights", flight_body(world))

    assert flight["flight_number"] == "PS101"
    tickets = (await auth_client.get(f"/flights/{flight['id']}/tickets")).json()
    assert [t["seat"] for t in tickets] == ["1A", "1B", "1C", "1D", "1E", "1F", "2A", "2B"]
    assert {t["status"] for t in tickets} == {"available"}
    assert {Decimal(t["price"]) for t in tickets} == {Decimal("120.50")}


async def test_get_single_ticket(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)
    flight = await post_ok(auth_client, "/flights", flight_body(world))
    first = (await auth_client.get(f"/flights/{flight['id']}/tickets")).json()[0]

    response = await auth_client.get(f"/tickets/{first['id']}")

    assert response.status_code == 200
    assert response.json() == first
    assert (await auth_client.get("/tickets/9999")).status_code == 404


async def test_ticket_status_filter(auth_client: AsyncClient, session: AsyncSession) -> None:
    world = await build_world(auth_client, seats_count=6)
    flight = await post_ok(auth_client, "/flights", flight_body(world))
    first = (await auth_client.get(f"/flights/{flight['id']}/tickets")).json()[0]
    await session.execute(
        update(TicketModel).where(TicketModel.id == first["id"]).values(status="booked")
    )
    await session.commit()

    available = await auth_client.get(
        f"/flights/{flight['id']}/tickets", params={"status": "available"}
    )
    booked = await auth_client.get(f"/flights/{flight['id']}/tickets", params={"status": "booked"})

    assert len(available.json()) == 5
    assert [t["id"] for t in booked.json()] == [first["id"]]


async def test_flight_rules_return_422(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)

    same_airport = flight_body(world, destination_id=world["kbp"])
    arrives_first = flight_body(world, arrival_time=(DEPARTURE - timedelta(hours=1)).isoformat())
    no_timezone = flight_body(world, departure_time="2027-01-10T08:00:00")
    free_flight = flight_body(world, price="0")

    for body in (same_airport, arrives_first, no_timezone, free_flight):
        assert (await auth_client.post("/flights", json=body)).status_code == 422, body


async def test_unknown_airport_or_airplane_returns_404(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)

    bad_airport = await auth_client.post("/flights", json=flight_body(world, origin_id=999))
    bad_airplane = await auth_client.post("/flights", json=flight_body(world, airplane_id=999))

    assert bad_airport.status_code == 404
    assert bad_airplane.status_code == 404


async def test_airplane_cannot_be_in_two_flights_at_once(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)
    await post_ok(auth_client, "/flights", flight_body(world))

    overlapping = flight_body(
        world,
        departure_time=(DEPARTURE + timedelta(minutes=30)).isoformat(),
        arrival_time=(DEPARTURE + timedelta(hours=2)).isoformat(),
    )
    response = await auth_client.post("/flights", json=overlapping)

    assert response.status_code == 409


async def test_back_to_back_flights_on_one_airplane_are_allowed(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)
    await post_ok(auth_client, "/flights", flight_body(world))

    next_flight = flight_body(
        world,
        flight_number="PS102",
        origin_id=world["lwo"],
        destination_id=world["kbp"],
        departure_time=(DEPARTURE + timedelta(hours=1)).isoformat(),
        arrival_time=(DEPARTURE + timedelta(hours=2)).isoformat(),
    )

    assert (await auth_client.post("/flights", json=next_flight)).status_code == 201


async def test_search_by_origin_destination_and_date(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)
    outbound = await post_ok(auth_client, "/flights", flight_body(world))
    next_day = DEPARTURE + timedelta(days=1)
    await post_ok(
        auth_client,
        "/flights",
        flight_body(
            world,
            flight_number="PS103",
            departure_time=next_day.isoformat(),
            arrival_time=(next_day + timedelta(hours=1)).isoformat(),
        ),
    )
    await post_ok(
        auth_client,
        "/flights",
        flight_body(
            world,
            flight_number="PS104",
            origin_id=world["lwo"],
            destination_id=world["kbp"],
            departure_time=(DEPARTURE + timedelta(hours=3)).isoformat(),
            arrival_time=(DEPARTURE + timedelta(hours=4)).isoformat(),
        ),
    )

    found = await auth_client.get(
        "/flights", params={"origin": "kbp", "destination": "LWO", "date": "2027-01-10"}
    )
    all_flights = await auth_client.get("/flights")
    by_origin = await auth_client.get("/flights", params={"origin": "LWO"})
    wrong_day = await auth_client.get("/flights", params={"date": "2027-02-01"})

    assert [f["id"] for f in found.json()] == [outbound["id"]]
    assert len(all_flights.json()) == 3
    assert [f["flight_number"] for f in by_origin.json()] == ["PS104"]
    assert wrong_day.json() == []


async def test_update_flight(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)
    flight = await post_ok(auth_client, "/flights", flight_body(world))

    # Keeping the same times must not clash with the flight itself.
    response = await auth_client.put(
        f"/flights/{flight['id']}", json=flight_body(world, price="99.00")
    )

    assert response.status_code == 200
    assert Decimal(response.json()["price"]) == Decimal("99.00")


async def test_airplane_of_a_flight_cannot_be_changed(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)
    flight = await post_ok(auth_client, "/flights", flight_body(world))
    other = await post_ok(
        auth_client,
        "/airplanes",
        {
            "registration": "UR-BBB",
            "model": "Airbus A320",
            "airline_id": world["airline"],
            "seats_count": 10,
        },
    )

    response = await auth_client.put(
        f"/flights/{flight['id']}", json=flight_body(world, airplane_id=other["id"])
    )

    assert response.status_code == 409


async def test_delete_flight_removes_its_tickets(auth_client: AsyncClient) -> None:
    world = await build_world(auth_client)
    flight = await post_ok(auth_client, "/flights", flight_body(world))
    ticket_id = (await auth_client.get(f"/flights/{flight['id']}/tickets")).json()[0]["id"]

    response = await auth_client.delete(f"/flights/{flight['id']}")

    assert response.status_code == 204
    assert (await auth_client.get(f"/flights/{flight['id']}")).status_code == 404
    assert (await auth_client.get(f"/tickets/{ticket_id}")).status_code == 404


async def test_flight_with_booked_ticket_cannot_be_deleted(
    auth_client: AsyncClient, session: AsyncSession
) -> None:
    world = await build_world(auth_client)
    flight = await post_ok(auth_client, "/flights", flight_body(world))
    await session.execute(
        update(TicketModel)
        .where(TicketModel.flight_id == flight["id"], TicketModel.seat == "1A")
        .values(status="booked")
    )
    await session.commit()

    response = await auth_client.delete(f"/flights/{flight['id']}")

    assert response.status_code == 409


async def test_tickets_of_unknown_flight_return_404(auth_client: AsyncClient) -> None:
    assert (await auth_client.get("/flights/999/tickets")).status_code == 404


async def test_flight_endpoints_require_a_key(client: AsyncClient) -> None:
    for path in ("/flights", "/flights/1", "/flights/1/tickets", "/tickets/1"):
        assert (await client.get(path)).status_code == 401, path
