from httpx import AsyncClient

AIRPLANE = {"registration": "UR-PSA", "model": "Boeing 737-800", "seats_count": 186}


async def create_airline(client: AsyncClient, name: str = "Ukraine Intl", code: str = "PS") -> dict:
    response = await client.post("/airlines", json={"name": name, "iata_code": code})
    assert response.status_code == 201, response.text
    return response.json()


async def create_airplane(client: AsyncClient, airline_id: int, **overrides: object) -> dict:
    response = await client.post(
        "/airplanes", json={**AIRPLANE, "airline_id": airline_id, **overrides}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_airline_crud(auth_client: AsyncClient) -> None:
    created = await create_airline(auth_client)
    assert created["iata_code"] == "PS"

    got = await auth_client.get(f"/airlines/{created['id']}")
    assert got.json() == created

    updated = await auth_client.put(
        f"/airlines/{created['id']}", json={"name": "UIA", "iata_code": "ps"}
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "UIA"
    assert updated.json()["iata_code"] == "PS"

    assert (await auth_client.get("/airlines")).json() == [updated.json()]
    assert (await auth_client.delete(f"/airlines/{created['id']}")).status_code == 204
    assert (await auth_client.get(f"/airlines/{created['id']}")).status_code == 404


async def test_duplicate_airline_code_returns_409(auth_client: AsyncClient) -> None:
    await create_airline(auth_client)

    response = await auth_client.post("/airlines", json={"name": "Other", "iata_code": "PS"})

    assert response.status_code == 409


async def test_invalid_airline_code_returns_422(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/airlines", json={"name": "Other", "iata_code": "TOOLONG"})

    assert response.status_code == 422


async def test_airplane_crud(auth_client: AsyncClient) -> None:
    airline = await create_airline(auth_client)
    created = await create_airplane(auth_client, airline["id"])
    assert created["seats_count"] == 186

    got = await auth_client.get(f"/airplanes/{created['id']}")
    assert got.json() == created

    body = {**AIRPLANE, "airline_id": airline["id"], "seats_count": 200}
    updated = await auth_client.put(f"/airplanes/{created['id']}", json=body)
    assert updated.status_code == 200
    assert updated.json()["seats_count"] == 200

    assert (await auth_client.get("/airplanes")).json() == [updated.json()]
    assert (await auth_client.delete(f"/airplanes/{created['id']}")).status_code == 204
    assert (await auth_client.get(f"/airplanes/{created['id']}")).status_code == 404


async def test_airplane_with_unknown_airline_returns_404(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/airplanes", json={**AIRPLANE, "airline_id": 999})

    assert response.status_code == 404


async def test_duplicate_registration_returns_409(auth_client: AsyncClient) -> None:
    airline = await create_airline(auth_client)
    await create_airplane(auth_client, airline["id"])

    response = await auth_client.post("/airplanes", json={**AIRPLANE, "airline_id": airline["id"]})

    assert response.status_code == 409


async def test_airplane_needs_positive_seats(auth_client: AsyncClient) -> None:
    airline = await create_airline(auth_client)

    response = await auth_client.post(
        "/airplanes", json={**AIRPLANE, "airline_id": airline["id"], "seats_count": 0}
    )

    assert response.status_code == 422


async def test_airline_with_airplanes_cannot_be_deleted(auth_client: AsyncClient) -> None:
    airline = await create_airline(auth_client)
    await create_airplane(auth_client, airline["id"])

    response = await auth_client.delete(f"/airlines/{airline['id']}")

    assert response.status_code == 409


async def test_all_reference_endpoints_require_a_key(client: AsyncClient) -> None:
    for path in ("/countries", "/airports", "/airlines", "/airplanes"):
        assert (await client.get(path)).status_code == 401, path
