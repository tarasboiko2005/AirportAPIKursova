from dataclasses import dataclass


@dataclass(frozen=True)
class ApiClient:
    """Whoever holds a valid API key. The API has no user accounts, the key is the identity."""

    id: int
    name: str
