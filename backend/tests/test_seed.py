from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from airport.infrastructure.db.models import (
    AirlineModel,
    AirplaneModel,
    AirportModel,
    CountryModel,
    FlightModel,
    TicketModel,
)
from airport.seed import seed
from airport.seed_data import AIRLINES, AIRPLANES, AIRPORTS, COUNTRIES, DAYS_AHEAD, ROUTES

TODAY = date(2030, 1, 10)
MODELS = (CountryModel, AirportModel, AirlineModel, AirplaneModel, FlightModel, TicketModel)


async def count(session: AsyncSession, model: type) -> int:
    return await session.scalar(select(func.count()).select_from(model)) or 0


async def test_seed_creates_all_sample_data(session: AsyncSession) -> None:
    report = await seed(session, today=TODAY)

    assert report["countries"].created == len(COUNTRIES)
    assert report["airports"].created == len(AIRPORTS)
    assert report["airlines"].created == len(AIRLINES)
    assert report["airplanes"].created == len(AIRPLANES)
    assert report["flights"].created == len(ROUTES) * DAYS_AHEAD
    assert await count(session, FlightModel) == len(ROUTES) * DAYS_AHEAD


async def test_every_flight_gets_one_ticket_per_seat(session: AsyncSession) -> None:
    await seed(session, today=TODAY)

    seats_by_plane = {registration: seats for registration, _, _, seats in AIRPLANES}
    expected = sum(seats_by_plane[route.registration] for route in ROUTES) * DAYS_AHEAD
    assert await count(session, TicketModel) == expected


async def test_running_the_seed_twice_creates_nothing_new(session: AsyncSession) -> None:
    await seed(session, today=TODAY)
    before = [await count(session, model) for model in MODELS]

    report = await seed(session, today=TODAY)

    assert all(result.created == 0 for result in report.values())
    assert report["flights"].skipped == len(ROUTES) * DAYS_AHEAD
    assert [await count(session, model) for model in MODELS] == before


async def test_a_later_run_only_adds_the_new_days(session: AsyncSession) -> None:
    await seed(session, today=TODAY)

    report = await seed(session, today=date(2030, 1, 11))

    # Moving one day forward reveals exactly one new day; the other six already exist.
    assert report["flights"].created == len(ROUTES)
    assert report["flights"].skipped == len(ROUTES) * (DAYS_AHEAD - 1)
