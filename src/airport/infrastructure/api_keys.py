import hashlib
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.infrastructure.db.models import ApiKeyModel


def generate_key() -> str:
    return secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    # The key is long and random, so plain SHA-256 is enough (slow hashes are for passwords).
    return hashlib.sha256(key.encode()).hexdigest()


async def create_api_key(session: AsyncSession, name: str) -> tuple[ApiKeyModel, str]:
    """Return the record and the raw key. The key is known only here; the DB keeps its hash."""
    key = generate_key()
    record = ApiKeyModel(name=name, key_hash=hash_key(key))
    session.add(record)
    await session.commit()
    return record, key


async def find_active_key(session: AsyncSession, key: str) -> ApiKeyModel | None:
    query = select(ApiKeyModel).where(
        ApiKeyModel.key_hash == hash_key(key),
        ApiKeyModel.is_active.is_(True),
    )
    return await session.scalar(query)
