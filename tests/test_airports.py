from httpx import AsyncClient

KYIV = {
    "name": "Boryspil International",
    "iata_code": "KBP",
    "city": "Kyiv",
    "latitude": 50.345,
    "longitude": 30.894,
}


async def create_country(client: AsyncClient) -> int:
    response = await client.post("/countries", json={"name": "Ukraine", "code": "UA"})
    return response.json()["id"]


async def create_airport(client: AsyncClient, country_id: int, **overrides: object) -> dict:
    body = {**KYIV, "country_id": country_id, **overrides}
    response = await client.post("/airports", json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_and_get_airport(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)

    created = await create_airport(auth_client, country_id)

    assert created["iata_code"] == "KBP"
    assert created["country_id"] == country_id
    response = await auth_client.get(f"/airports/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


async def test_iata_code_is_normalized_to_uppercase(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)

    created = await create_airport(auth_client, country_id, iata_code="kbp")

    assert created["iata_code"] == "KBP"


async def test_airport_with_unknown_country_returns_404(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/airports", json={**KYIV, "country_id": 999})

    assert response.status_code == 404


async def test_duplicate_iata_code_returns_409(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)
    await create_airport(auth_client, country_id)

    response = await auth_client.post("/airports", json={**KYIV, "country_id": country_id})

    assert response.status_code == 409


async def test_invalid_coordinates_return_422(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)

    response = await auth_client.post(
        "/airports", json={**KYIV, "country_id": country_id, "latitude": 123}
    )

    assert response.status_code == 422


async def test_update_airport(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)
    created = await create_airport(auth_client, country_id)

    body = {**KYIV, "country_id": country_id, "name": "Kyiv Boryspil"}
    response = await auth_client.put(f"/airports/{created['id']}", json=body)

    assert response.status_code == 200
    assert response.json()["name"] == "Kyiv Boryspil"


async def test_delete_airport(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)
    created = await create_airport(auth_client, country_id)

    assert (await auth_client.delete(f"/airports/{created['id']}")).status_code == 204
    assert (await auth_client.get(f"/airports/{created['id']}")).status_code == 404


async def test_list_airports(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)
    await create_airport(auth_client, country_id, iata_code="KBP")
    await create_airport(auth_client, country_id, iata_code="LWO", city="Lviv")

    response = await auth_client.get("/airports")

    assert [a["iata_code"] for a in response.json()] == ["KBP", "LWO"]


async def test_country_with_airports_cannot_be_deleted(auth_client: AsyncClient) -> None:
    country_id = await create_country(auth_client)
    await create_airport(auth_client, country_id)

    response = await auth_client.delete(f"/countries/{country_id}")

    assert response.status_code == 409
