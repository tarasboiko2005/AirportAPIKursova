"""Fills an empty (or partly filled) database with sample data.

Safe to run again: every record is looked up by its natural key (country code, IATA code,
registration, plane + departure time) and created only if it is missing.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from airport.application.airlines import AirlineService, AirplaneService
from airport.application.flights import FlightService
from airport.application.geography import AirportService, CountryService
from airport.domain.airlines.entities import Airline, Airplane
from airport.domain.flights.entities import Flight
from airport.domain.geography.entities import Airport, Country
from airport.infrastructure.repositories.airlines import SqlAirlineRepository, SqlAirplaneRepository
from airport.infrastructure.repositories.flights import SqlFlightRepository, SqlTicketRepository
from airport.infrastructure.repositories.geography import SqlAirportRepository, SqlCountryRepository
from airport.seed_data import AIRLINES, AIRPLANES, AIRPORTS, COUNTRIES, DAYS_AHEAD, ROUTES

# Larger than any list in the sample data, so one call returns everything that exists.
EVERYTHING = 10_000


@dataclass
class SeedResult:
    created: int = 0
    skipped: int = 0  # already in the database


async def seed(session: AsyncSession, today: date | None = None) -> dict[str, SeedResult]:
    """Create the sample data. `today` is a parameter so tests can use a fixed date."""
    today = today or datetime.now(UTC).date()
    countries = SqlCountryRepository(session)
    airports = SqlAirportRepository(session)
    airlines = SqlAirlineRepository(session)
    airplanes = SqlAirplaneRepository(session)
    country_service = CountryService(countries)
    airport_service = AirportService(airports, countries)
    airline_service = AirlineService(airlines)
    airplane_service = AirplaneService(airplanes, airlines)
    flight_service = FlightService(
        SqlFlightRepository(session), SqlTicketRepository(session), airports, airplanes
    )
    report = {
        name: SeedResult() for name in ("countries", "airports", "airlines", "airplanes", "flights")
    }

    country_ids = {c.code: c.id for c in await country_service.list_all(EVERYTHING, 0)}
    for name, code in COUNTRIES:
        if code in country_ids:
            report["countries"].skipped += 1
            continue
        country = await country_service.create(Country(name=name, code=code))
        country_ids[code] = country.id
        report["countries"].created += 1

    airport_ids = {a.iata_code: a.id for a in await airport_service.list_all(EVERYTHING, 0)}
    for name, iata, city, country_code, latitude, longitude in AIRPORTS:
        if iata in airport_ids:
            report["airports"].skipped += 1
            continue
        airport = await airport_service.create(
            Airport(
                name=name,
                iata_code=iata,
                city=city,
                country_id=country_ids[country_code],
                latitude=latitude,
                longitude=longitude,
            )
        )
        airport_ids[iata] = airport.id
        report["airports"].created += 1

    airline_ids = {a.iata_code: a.id for a in await airline_service.list_all(EVERYTHING, 0)}
    for name, iata in AIRLINES:
        if iata in airline_ids:
            report["airlines"].skipped += 1
            continue
        airline = await airline_service.create(Airline(name=name, iata_code=iata))
        airline_ids[iata] = airline.id
        report["airlines"].created += 1

    airplane_ids = {p.registration: p.id for p in await airplane_service.list_all(EVERYTHING, 0)}
    for registration, model, airline_code, seats in AIRPLANES:
        if registration in airplane_ids:
            report["airplanes"].skipped += 1
            continue
        airplane = await airplane_service.create(
            Airplane(
                registration=registration,
                model=model,
                airline_id=airline_ids[airline_code],
                seats_count=seats,
            )
        )
        airplane_ids[registration] = airplane.id
        report["airplanes"].created += 1

    for offset in range(1, DAYS_AHEAD + 1):
        day = today + timedelta(days=offset)
        # One query per day: which (plane, departure) pairs already exist on this date.
        existing = {
            (f.airplane_id, f.departure_time)
            for f in await flight_service.list_all(EVERYTHING, 0, departure_date=day)
        }
        for route in ROUTES:
            departure = datetime.combine(day, route.departs, tzinfo=UTC)
            airplane_id = airplane_ids[route.registration]
            if (airplane_id, departure) in existing:
                report["flights"].skipped += 1
                continue
            # The service also creates one ticket per seat of the plane.
            await flight_service.create(
                Flight(
                    flight_number=route.flight_number,
                    origin_id=airport_ids[route.origin],
                    destination_id=airport_ids[route.destination],
                    airplane_id=airplane_id,
                    departure_time=departure,
                    arrival_time=departure + timedelta(minutes=route.minutes),
                    price=route.price,
                )
            )
            report["flights"].created += 1
    return report
