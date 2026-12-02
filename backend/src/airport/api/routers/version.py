from fastapi import APIRouter

from airport.version import APP_VERSION, get_git_commit

router = APIRouter(tags=["service"])


@router.get("/version")
async def get_version() -> dict[str, str]:
    return {"version": APP_VERSION, "git_commit": get_git_commit()}
