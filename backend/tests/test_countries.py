from httpx import AsyncClient


async def create_country(client: AsyncClient, name: str = "Ukraine", code: str = "UA") -> dict:
    response = await client.post("/countries", json={"name": name, "code": code})
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_and_get_country(auth_client: AsyncClient) -> None:
    created = await create_country(auth_client)

    assert created == {"id": created["id"], "name": "Ukraine", "code": "UA"}
    response = await auth_client.get(f"/countries/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


async def test_code_is_normalized_to_uppercase(auth_client: AsyncClient) -> None:
    created = await create_country(auth_client, code="pl")

    assert created["code"] == "PL"


async def test_list_countries_supports_limit_and_offset(auth_client: AsyncClient) -> None:
    await create_country(auth_client, "Ukraine", "UA")
    await create_country(auth_client, "Poland", "PL")
    await create_country(auth_client, "Germany", "DE")

    response = await auth_client.get("/countries", params={"limit": 2, "offset": 1})

    assert [c["code"] for c in response.json()] == ["PL", "DE"]


async def test_duplicate_code_returns_409(auth_client: AsyncClient) -> None:
    await create_country(auth_client)

    response = await auth_client.post("/countries", json={"name": "Other", "code": "UA"})

    assert response.status_code == 409
    assert "detail" in response.json()


async def test_invalid_code_returns_422(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/countries", json={"name": "Ukraine", "code": "UKR"})

    assert response.status_code == 422


async def test_update_country(auth_client: AsyncClient) -> None:
    created = await create_country(auth_client)

    response = await auth_client.put(
        f"/countries/{created['id']}", json={"name": "Ukraine (UA)", "code": "UA"}
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Ukraine (UA)"


async def test_update_to_taken_code_returns_409(auth_client: AsyncClient) -> None:
    await create_country(auth_client, "Ukraine", "UA")
    poland = await create_country(auth_client, "Poland", "PL")

    response = await auth_client.put(
        f"/countries/{poland['id']}", json={"name": "Poland", "code": "UA"}
    )

    assert response.status_code == 409


async def test_delete_country(auth_client: AsyncClient) -> None:
    created = await create_country(auth_client)

    delete_response = await auth_client.delete(f"/countries/{created['id']}")
    get_response = await auth_client.get(f"/countries/{created['id']}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404


async def test_missing_country_returns_404(auth_client: AsyncClient) -> None:
    assert (await auth_client.get("/countries/999")).status_code == 404
    assert (await auth_client.delete("/countries/999")).status_code == 404
    body = {"name": "X", "code": "XX"}
    assert (await auth_client.put("/countries/999", json=body)).status_code == 404
