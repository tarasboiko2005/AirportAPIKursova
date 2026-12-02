from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from airport.infrastructure.api_keys import SqlApiClientRepository, hash_key
from airport.infrastructure.db.models import ApiKeyModel


async def test_missing_key_returns_401(client: AsyncClient) -> None:
    response = await client.get("/countries")

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid API key"}


async def test_wrong_key_returns_401(client: AsyncClient) -> None:
    response = await client.get("/countries", headers={"X-API-Key": "not-a-real-key"})

    assert response.status_code == 401


async def test_valid_key_gives_access(client: AsyncClient, session: AsyncSession) -> None:
    _, key = await SqlApiClientRepository(session).create("test-client")

    response = await client.get("/countries", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == []


async def test_disabled_key_returns_401(client: AsyncClient, session: AsyncSession) -> None:
    client_record, key = await SqlApiClientRepository(session).create("old-client")
    await session.execute(
        update(ApiKeyModel).where(ApiKeyModel.id == client_record.id).values(is_active=False)
    )
    await session.commit()

    response = await client.get("/countries", headers={"X-API-Key": key})

    assert response.status_code == 401


async def test_database_stores_only_the_hash(session: AsyncSession) -> None:
    _, key = await SqlApiClientRepository(session).create("test-client")

    stored = await session.scalar(select(ApiKeyModel.key_hash))

    assert stored == hash_key(key)
    assert stored != key


async def test_service_endpoints_do_not_need_a_key(client: AsyncClient) -> None:
    for path in ("/health", "/version", "/docs", "/openapi.json"):
        response = await client.get(path)
        assert response.status_code == 200, path


async def test_openapi_declares_api_key_scheme(client: AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    schemes = schema["components"]["securitySchemes"]
    assert schemes["APIKeyHeader"] == {"type": "apiKey", "in": "header", "name": "X-API-Key"}
