import hashlib
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.domain.clients.entities import ApiClient
from airport.infrastructure.db.models import ApiKeyModel


def generate_key() -> str:
    return secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    # The key is long and random, so plain SHA-256 is enough (slow hashes are for passwords).
    return hashlib.sha256(key.encode()).hexdigest()


def _to_entity(model: ApiKeyModel) -> ApiClient:
    # The only place where a key record turns into the domain entity, so nothing above
    # infrastructure ever sees the table row (or its hash).
    return ApiClient(
        id=model.id, name=model.name, rate_limit_per_minute=model.rate_limit_per_minute
    )


class SqlApiClientRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, name: str, rate_limit_per_minute: int | None = None
    ) -> tuple[ApiClient, str]:
        # The entity validates the limit, so a bad value never reaches the database.
        ApiClient(id=0, name=name, rate_limit_per_minute=rate_limit_per_minute)
        # The raw key is known only here; the database keeps its hash.
        key = generate_key()
        model = ApiKeyModel(
            name=name, key_hash=hash_key(key), rate_limit_per_minute=rate_limit_per_minute
        )
        self._session.add(model)
        await self._session.commit()
        return _to_entity(model), key

    async def find_by_key(self, key: str) -> ApiClient | None:
        query = select(ApiKeyModel).where(
            ApiKeyModel.key_hash == hash_key(key),
            ApiKeyModel.is_active.is_(True),
        )
        model = await self._session.scalar(query)
        return _to_entity(model) if model else None
