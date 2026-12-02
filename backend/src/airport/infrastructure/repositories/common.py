from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from airport.domain.errors import ConflictError


async def commit_or_raise_conflict(session: AsyncSession, message: str) -> None:
    """Commit, turning a database constraint violation (unique, foreign key) into ConflictError."""
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError(message) from exc


def as_utc(value: datetime) -> datetime:
    # Postgres returns aware datetimes, SQLite (used in tests) returns naive ones.
    # Everything is stored in UTC, so a naive value can safely be marked as UTC.
    return value if value.tzinfo else value.replace(tzinfo=UTC)
