"""Guards the security-relevant choices of the deployment files (deploy/ in the repository root).

These files cannot be run in CI (they need Docker, a server and a domain), but the properties
below are easy to break by accident while editing them, and breaking them silently is costly.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml  # installed together with uvicorn[standard]

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
COMPOSE = DEPLOY / "docker-compose.prod.yml"


@pytest.fixture(scope="module")
def services() -> dict[str, dict[str, Any]]:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


def api_command(services: dict[str, dict[str, Any]]) -> str:
    return " ".join(str(part) for part in services["api"]["command"])


def test_database_and_redis_publish_no_ports(services: dict[str, dict[str, Any]]) -> None:
    assert "ports" not in services["postgres"]
    assert "ports" not in services["redis"]


def test_the_api_is_published_on_the_loopback_address_only(
    services: dict[str, dict[str, Any]],
) -> None:
    # Anything else would let people reach the API without Nginx (and forge X-Forwarded-For).
    assert services["api"]["ports"] == ["127.0.0.1:8000:8000"]


def test_every_service_has_a_memory_limit_and_restarts(
    services: dict[str, dict[str, Any]],
) -> None:
    for name, service in services.items():
        assert "mem_limit" in service, name
        assert service["restart"] == "unless-stopped", name


def test_uvicorn_runs_one_worker_behind_the_proxy_without_reload(
    services: dict[str, dict[str, Any]],
) -> None:
    command = api_command(services)

    assert "--workers 1" in command
    assert "--proxy-headers" in command
    assert "--forwarded-allow-ips='*'" in command
    assert "--reload" not in command
    assert "alembic upgrade head" in command


def test_secrets_are_read_from_the_environment_not_written_in_the_file() -> None:
    text = COMPOSE.read_text(encoding="utf-8")

    assert "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?" in text
    assert not re.search(r"sk_test_\w{8,}|sk_live_|AIza|AQ\.", text)


def test_the_example_env_file_holds_only_placeholders() -> None:
    text = (DEPLOY / "production.env.example").read_text(encoding="utf-8")

    assert not re.search(r"sk_test_[A-Za-z0-9]{8,}|sk_live_|AIza[A-Za-z0-9]{10,}", text)
    assert "<sk_test_...>" in text


def nginx_templates() -> list[Path]:
    return sorted((DEPLOY / "nginx").glob("*.conf.template"))


def test_the_domains_are_placeholders_not_written_in_the_files() -> None:
    api = (DEPLOY / "nginx" / "api.conf.template").read_text(encoding="utf-8")
    app = (DEPLOY / "nginx" / "app.conf.template").read_text(encoding="utf-8")

    assert "server_name ${API_DOMAIN};" in api
    assert "server_name ${APP_DOMAIN};" in app
    for path in [*DEPLOY.rglob("*"), DEPLOY.parent / "docs" / "deploy.md"]:
        if path.is_file() and path.exists():
            assert "politechlinux" not in path.read_text(encoding="utf-8"), path


def test_nginx_replaces_the_forwarded_for_header_instead_of_appending() -> None:
    # uvicorn trusts the header ("*"), so a client must not be able to put its own address first.
    for path in nginx_templates():
        text = path.read_text(encoding="utf-8")
        assert "$proxy_add_x_forwarded_for" not in text, path
    api = (DEPLOY / "nginx" / "api.conf.template").read_text(encoding="utf-8")
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in api


def test_nginx_forwards_the_websocket_of_the_chat() -> None:
    api = (DEPLOY / "nginx" / "api.conf.template").read_text(encoding="utf-8")

    assert "location /ws/" in api
    assert "proxy_set_header Upgrade $http_upgrade;" in api
