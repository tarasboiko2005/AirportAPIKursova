from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.application.usage import EndpointUsage, UsageReport
from airport.infrastructure.db.models import RequestLogModel
from airport.infrastructure.repositories.common import as_utc


class SqlUsageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def usage_since(self, api_key_id: int, since: datetime, top: int) -> UsageReport:
        # Every query filters on the key first: nobody can see another key's requests.
        mine = (RequestLogModel.api_key_id == api_key_id, RequestLogModel.created_at >= since)

        status_rows = await self._session.execute(
            select(RequestLogModel.status_code, func.count())
            .where(*mine)
            .group_by(RequestLogModel.status_code)
        )
        by_status = {code: count for code, count in status_rows}

        # Old rows have no route yet, so the concrete path stands in for it.
        endpoint = func.coalesce(RequestLogModel.route, RequestLogModel.path)
        top_rows = await self._session.execute(
            select(RequestLogModel.method, endpoint, func.count().label("requests"))
            .where(*mine)
            .group_by(RequestLogModel.method, endpoint)
            # The second and third sort keys make equal counts come out in a stable order.
            .order_by(func.count().desc(), endpoint, RequestLogModel.method)
            .limit(top)
        )

        average = await self._session.scalar(
            select(func.avg(RequestLogModel.duration_ms)).where(*mine)
        )
        last = await self._session.scalar(
            select(func.max(RequestLogModel.created_at)).where(
                RequestLogModel.api_key_id == api_key_id
            )
        )

        return UsageReport(
            since=since,
            total_requests=sum(by_status.values()),
            by_status=by_status,
            top_endpoints=[EndpointUsage(m, e, n) for m, e, n in top_rows],
            average_duration_ms=round(average, 2) if average is not None else None,
            last_request_at=as_utc(last) if last is not None else None,
        )
