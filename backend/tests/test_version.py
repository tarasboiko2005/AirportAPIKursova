import subprocess
from collections.abc import Iterator

import pytest
from httpx import ASGITransport, AsyncClient

from airport import version as version_module
from airport.api.main import app
from airport.config import get_settings


@pytest.fixture(autouse=True)
def clear_caches() -> Iterator[None]:
    # The hash and settings are cached, but tests need different environment values.
    get_settings.cache_clear()
    version_module.get_git_commit.cache_clear()
    yield
    get_settings.cache_clear()
    version_module.get_git_commit.cache_clear()


def make_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_version_is_public_and_returns_static_version() -> None:
    async with make_client() as client:
        response = await client.get("/version")

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "1.1.0"
    assert body["git_commit"]


async def test_git_commit_from_env_has_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_COMMIT", "abc1234")

    async with make_client() as client:
        response = await client.get("/version")

    assert response.json()["git_commit"] == "abc1234"


async def test_git_commit_is_unknown_when_git_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.setattr(version_module.subprocess, "run", _raise_file_not_found)

    async with make_client() as client:
        response = await client.get("/version")

    assert response.json()["git_commit"] == "unknown"


def _raise_file_not_found(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
    raise FileNotFoundError("git")


async def test_docs_and_openapi_are_public() -> None:
    async with make_client() as client:
        docs = await client.get("/docs")
        openapi = await client.get("/openapi.json")

    assert docs.status_code == 200
    assert openapi.status_code == 200
    assert "/version" in openapi.json()["paths"]


async def test_openapi_shows_the_same_version_as_the_version_endpoint() -> None:
    async with make_client() as client:
        served = (await client.get("/version")).json()["version"]
        schema = (await client.get("/openapi.json")).json()

    assert schema["info"]["version"] == served == "1.1.0"
