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
