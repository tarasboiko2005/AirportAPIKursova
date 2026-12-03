import pytest
from httpx import AsyncClient

from airport.config import Settings
from tests.helpers import FRONTEND_ORIGIN


async def test_allowed_origin_gets_cors_headers(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": FRONTEND_ORIGIN})

    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


async def test_other_origin_gets_no_cors_headers(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": "http://evil.test"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


async def test_preflight_with_api_key_header_is_allowed(client: AsyncClient) -> None:
    response = await client.options(
        "/orders",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-api-key,content-type",
        },
    )

    # The preflight is answered by the CORS layer itself, without an API key.
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert "x-api-key" in response.headers["access-control-allow-headers"].lower()


async def test_error_answers_are_readable_by_the_browser(client: AsyncClient) -> None:
    response = await client.get("/countries", headers={"Origin": FRONTEND_ORIGIN})

    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_origins_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example")

    assert Settings().cors_origin_list == ["https://a.example", "https://b.example"]


def test_default_origin_is_the_vite_dev_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    assert Settings(_env_file=None).cors_origin_list == ["http://localhost:5173"]


async def test_browser_may_read_the_rate_limit_headers(client: AsyncClient) -> None:
    # Without expose_headers a script in the browser cannot see these, even though they are sent.
    response = await client.get("/health", headers={"Origin": FRONTEND_ORIGIN})

    exposed = {
        name.strip().lower()
        for name in response.headers["access-control-expose-headers"].split(",")
    }
    assert {
        "retry-after",
        "x-ratelimit-limit",
        "x-ratelimit-remaining",
        "x-ratelimit-reset",
    } <= exposed
