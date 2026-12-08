from collections.abc import Iterator
from pathlib import Path

import pytest
from httpx import AsyncClient

from airport.config import Settings, get_settings

AUTHOR = {"name": "Бойко Тарас", "group": "КІСК-11"}


@pytest.fixture(autouse=True)
def default_author(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # A developer's own .env or shell must not change what these tests expect: environment
    # variables win over .env, and settings are cached, so the cache is cleared too.
    monkeypatch.setenv("AUTHOR_NAME", Settings.model_fields["author_name"].default)
    monkeypatch.setenv("AUTHOR_GROUP", Settings.model_fields["author_group"].default)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def test_about_is_public_and_returns_the_author(client: AsyncClient) -> None:
    response = await client.get("/about")  # no X-API-Key header

    assert response.status_code == 200
    assert response.json() == AUTHOR


def test_the_defaults_are_the_author() -> None:
    settings = Settings.model_fields

    assert settings["author_name"].default == AUTHOR["name"]
    assert settings["author_group"].default == AUTHOR["group"]


async def test_the_author_can_be_changed_through_the_environment(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AUTHOR_NAME", "Інший Автор")
    monkeypatch.setenv("AUTHOR_GROUP", "XX-1")
    get_settings.cache_clear()

    response = await client.get("/about")

    assert response.json() == {"name": "Інший Автор", "group": "XX-1"}


def test_cyrillic_values_are_read_correctly_from_an_env_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("AUTHOR_NAME")
    env_file = tmp_path / ".env"
    env_file.write_text("AUTHOR_NAME=Шевченко Тарас\n", encoding="utf-8")

    assert Settings(_env_file=env_file).author_name == "Шевченко Тарас"


async def test_about_is_in_the_openapi_map_without_a_key(client: AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    operation = schema["paths"]["/about"]["get"]
    assert operation["tags"] == ["service"]
    assert operation["summary"] == "Who made this project"
    assert operation["description"]
    assert "security" not in operation  # public, unlike the business endpoints
    reference = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    assert reference == "#/components/schemas/AboutOut"
    assert set(schema["components"]["schemas"]["AboutOut"]["required"]) == {"name", "group"}
