from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Secret (sk_) and restricted (rk_) keys of Stripe's test mode. Live keys are refused on purpose.
STRIPE_TEST_KEY_PREFIXES = ("sk_test_", "rk_test_")


class Settings(BaseSettings):
    """Settings from environment variables (or .env), so the code is deploy-ready."""

    # hide_input_in_errors: a rejected Stripe key must not be printed in the error message.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str = "postgresql+asyncpg://airport:airport@localhost:5432/airport"
    redis_url: str = "redis://localhost:6379/0"
    rate_limit_per_minute: int = 60
    order_expiry_check_seconds: int = 60
    # Open-Meteo refreshes its "current" data every 15 minutes, so 10 minutes is a safe cache.
    weather_cache_seconds: int = 600
    # Empty means "detect via git" (see airport.version).
    git_commit: str = ""

    # The author of the project, served by GET /about. Data, not code, so it can be changed
    # through the environment.
    author_name: str = "Бойко Тарас"
    author_group: str = "КІСК-11"

    # Key of Google's Gemini API for the chat assistant. Empty means the assistant is switched
    # off: the chat answers that it is not configured.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Websites allowed to call the API from a browser, comma separated. The default is the
    # Vite dev server; on a server it is set to the real frontend address.
    cors_origins: str = "http://localhost:5173"

    # Empty means payments are not configured: the payment endpoints answer 503.
    stripe_secret_key: str = ""
    # Where Stripe sends the customer after paying or cancelling: pages of the frontend.
    # Stripe replaces {CHECKOUT_SESSION_ID} with the real session id.
    payment_success_url: str = (
        "http://localhost:5173/payment/success?session_id={CHECKOUT_SESSION_ID}"
    )
    payment_cancel_url: str = "http://localhost:5173/payment/cancelled"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @field_validator("stripe_secret_key")
    @classmethod
    def only_test_mode_keys(cls, value: str) -> str:
        if value and not value.startswith(STRIPE_TEST_KEY_PREFIXES):
            raise ValueError("Stripe key must be a test-mode key (sk_test_... or rk_test_...)")
        return value


@lru_cache
def get_settings() -> Settings:
    # Cached so .env is not re-read on every request.
    return Settings()
