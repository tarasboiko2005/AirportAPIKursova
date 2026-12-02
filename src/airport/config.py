from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Налаштування зі змінних середовища (або .env), щоб код був готовий до деплою."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://airport:airport@localhost:5432/airport"
    redis_url: str = "redis://localhost:6379/0"
    rate_limit_per_minute: int = 60
    # Порожнє значення означає "визначити через git" (етап 2).
    git_commit: str = ""


@lru_cache
def get_settings() -> Settings:
    # Кеш, щоб .env не перечитувався на кожен запит.
    return Settings()
