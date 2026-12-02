from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.infrastructure.api_keys import create_api_key, hash_key
from airport.infrastructure.db.models import ApiKeyModel


async def test_missing_key_returns_401(client: AsyncClient) -> None:
    response = await client.get("/_protected")

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid API key"}


async def test_wrong_key_returns_401(client: AsyncClient) -> None:
    response = await client.get("/_protected", headers={"X-API-Key": "not-a-real-key"})

    assert response.status_code == 401


async def test_valid_key_gives_access(client: AsyncClient, session: AsyncSession) -> None:
    _, key = await create_api_key(session, "test-client")

    response = await client.get("/_protected", headers={"X-API-Key": key})

    assert response.status_code == 200
    assert response.json() == {"client": "test-client"}


async def test_disabled_key_returns_401(client: AsyncClient, session: AsyncSession) -> None:
    record, key = await create_api_key(session, "old-client")
    record.is_active = False
    await session.commit()

    response = await client.get("/_protected", headers={"X-API-Key": key})

    assert response.status_code == 401


async def test_database_stores_only_the_hash(session: AsyncSession) -> None:
    _, key = await create_api_key(session, "test-client")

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
