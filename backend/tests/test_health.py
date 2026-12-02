from httpx import ASGITransport, AsyncClient

from airport.api.main import app


async def test_health_is_public_and_returns_ok() -> None:
    # No X-API-Key header: /health is a service endpoint and must stay public.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
