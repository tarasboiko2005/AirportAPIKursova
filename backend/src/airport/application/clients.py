from typing import Protocol

from airport.domain.clients.entities import ApiClient


class ApiClientRepository(Protocol):
    async def create(self, name: str) -> tuple[ApiClient, str]:
        """Create a client and return it with its raw key. The key is shown once, never stored."""
        ...

    async def find_by_key(self, key: str) -> ApiClient | None:
        """The client owning this raw key, or None if the key is unknown or switched off."""
        ...
