from fastapi import APIRouter
from fastapi.responses import JSONResponse

from airport.api.dependencies import ReadinessServiceDep

router = APIRouter(tags=["service"])


@router.get("/health")
async def health() -> dict[str, str]:
    # Only "the process is alive": no dependency is touched, so it answers even if they are down.
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(service: ReadinessServiceDep) -> JSONResponse:
    """Can this instance serve requests? Checks PostgreSQL and Redis.

    200 when both answer ("ok") or when only Redis is away ("degraded": the rate limit is skipped
    but everything else works). 503 when the database is down. The body only says up or down, never
    why, because this endpoint is public.
    """
    report = await service.check()
    return JSONResponse(
        status_code=200 if report.database else 503,
        content={
            "status": report.status,
            "database": "ok" if report.database else "down",
            "redis": "ok" if report.redis else "down",
        },
    )
