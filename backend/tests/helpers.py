from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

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


# The origin the test app lets through CORS (see conftest.py).
FRONTEND_ORIGIN = "http://frontend.test"
