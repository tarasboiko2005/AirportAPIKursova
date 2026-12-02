from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings from environment variables (or .env), so the code is deploy-ready."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://airport:airport@localhost:5432/airport"
    redis_url: str = "redis://localhost:6379/0"
    rate_limit_per_minute: int = 60
    order_expiry_check_seconds: int = 60
    # Empty means "detect via git" (see airport.version).
    git_commit: str = ""


@lru_cache
def get_settings() -> Settings:
    # Cached so .env is not re-read on every request.
    return Settings()
