from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from airport.infrastructure.db.models import RequestLogModel


class RequestLogWriter:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def write(
        self,
        api_key_id: int | None,
        method: str,
        path: str,
        status_code: int,
        duration_ms: float,
        created_at: datetime,
        request_id: str | None = None,
        route: str | None = None,
    ) -> None:
        # Its own session: the log is written after the request, outside the request's session.
        async with self._session_factory() as session:
            session.add(
                RequestLogModel(
                    api_key_id=api_key_id,
                    method=method,
                    path=path[:255],
                    status_code=status_code,
                    duration_ms=duration_ms,
                    created_at=created_at,
                    request_id=request_id,
                    route=route[:255] if route else None,
                )
            )
            await session.commit()
