from fastapi import APIRouter

from airport.api.schemas.about import AboutOut
from airport.config import get_settings

router = APIRouter(tags=["service"])


@router.get(
    "/about",
    response_model=AboutOut,
    summary="Who made this project",
    description="Name and study group of the project's author. Public: no API key is needed.",
)
async def get_about() -> AboutOut:
    settings = get_settings()
    return AboutOut(name=settings.author_name, group=settings.author_group)
