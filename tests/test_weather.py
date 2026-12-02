from httpx import AsyncClient

from tests.fakes import FakeWeatherProvider


async def create_airport(client: AsyncClient, iata: str = "KBP") -> dict:
    country = await client.post("/countries", json={"name": "Ukraine", "code": "UA"})
    response = await client.post(
        "/airports",
        json={
            "name": "Boryspil",
            "iata_code": iata,
            "city": "Kyiv",
            "country_id": country.json()["id"],
            "latitude": 50.345,
            "longitude": 30.894,
        },
    )
    return response.json()


async def test_weather_for_an_airport(
    auth_client: AsyncClient, weather: FakeWeatherProvider
) -> None:
    await create_airport(auth_client)

    response = await auth_client.get("/airports/KBP/weather")

    assert response.status_code == 200
    assert response.json() == {
        "airport_iata": "KBP",
        "city": "Kyiv",
        "temperature_c": -3.5,
        "wind_speed_kmh": 14.0,
        "weather_code": 71,
        "description": "Light snow",
        "observed_at": "2027-01-01T12:00:00Z",
        "source": "open-meteo",
    }
    # The coordinates come from the airport record, not from the client.
    assert weather.requests == [(50.345, 30.894)]


async def test_iata_code_in_the_path_is_case_insensitive(auth_client: AsyncClient) -> None:
    await create_airport(auth_client)

    assert (await auth_client.get("/airports/kbp/weather")).status_code == 200


async def test_unknown_airport_returns_404(
    auth_client: AsyncClient, weather: FakeWeatherProvider
) -> None:
    response = await auth_client.get("/airports/XXX/weather")

    assert response.status_code == 404
    assert weather.requests == []  # no point asking the weather service


async def test_malformed_iata_code_returns_422(auth_client: AsyncClient) -> None:
    assert (await auth_client.get("/airports/KBPX/weather")).status_code == 422


async def test_weather_outage_returns_503_not_500(
    auth_client: AsyncClient, weather: FakeWeatherProvider
) -> None:
    await create_airport(auth_client)
    weather.is_down = True

    response = await auth_client.get("/airports/KBP/weather")

    assert response.status_code == 503
    assert response.json() == {"detail": "Weather service is unavailable"}


async def test_weather_requires_a_key(client: AsyncClient) -> None:
    assert (await client.get("/airports/KBP/weather")).status_code == 401
