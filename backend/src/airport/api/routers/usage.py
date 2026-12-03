from fastapi import APIRouter

from airport.api.dependencies import ClientDep, UsageServiceDep
from airport.api.schemas.usage import EndpointUsageOut, UsageOut

router = APIRouter(tags=["usage"])


@router.get("/usage", response_model=UsageOut)
async def get_usage(client: ClientDep, service: UsageServiceDep) -> UsageOut:
    """What the calling key did in the last 24 hours. Other keys' requests are never included.

    The call itself is not in the numbers: it is written to the log after the answer is sent.
    """
    report = await service.for_client(client.id)
    return UsageOut(
        since=report.since,
        total_requests=report.total_requests,
        by_status={str(code): count for code, count in sorted(report.by_status.items())},
        top_endpoints=[
            EndpointUsageOut(method=e.method, endpoint=e.endpoint, requests=e.requests)
            for e in report.top_endpoints
        ],
        average_duration_ms=report.average_duration_ms,
        last_request_at=report.last_request_at,
    )
