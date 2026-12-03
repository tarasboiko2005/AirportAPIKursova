from dataclasses import dataclass

from airport.domain.errors import InvalidValueError


@dataclass(frozen=True)
class ApiClient:
    """Whoever holds a valid API key. The API has no user accounts, the key is the identity."""

    id: int
    name: str
    # Requests per minute for this key only; None means the global default applies.
    rate_limit_per_minute: int | None = None

    def __post_init__(self) -> None:
        # 0 would block the key completely and a negative number makes no sense, so both are
        # refused here instead of being discovered later as a stream of 429 answers.
        if self.rate_limit_per_minute is not None and self.rate_limit_per_minute < 1:
            raise InvalidValueError("Rate limit must be at least 1 request per minute")
