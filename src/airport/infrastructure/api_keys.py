import hashlib
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.infrastructure.db.models import ApiKeyModel


def generate_key() -> str:
    return secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    # Ключ довгий і випадковий, тому швидкого SHA-256 достатньо (повільні хеші для паролів).
    return hashlib.sha256(key.encode()).hexdigest()


async def create_api_key(session: AsyncSession, name: str) -> tuple[ApiKeyModel, str]:
    """Повертає запис і сам ключ. Ключ відомий тільки тут, далі в БД лишається його хеш."""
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
