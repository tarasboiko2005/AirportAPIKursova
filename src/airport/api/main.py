from fastapi import Depends, FastAPI

from airport.api.dependencies import require_api_key
from airport.api.errors import register_error_handlers
from airport.api.routers import (
    airlines,
    airplanes,
    airports,
    countries,
    flights,
    health,
    tickets,
    version,
)


def create_app() -> FastAPI:
    app = FastAPI(title="Airport API")
    register_error_handlers(app)
    # Service routers are mounted without the API key check.
    app.include_router(health.router)
    app.include_router(version.router)

    # Every business router requires a valid X-API-Key.
    protected = [Depends(require_api_key)]
    app.include_router(countries.router, dependencies=protected)
    app.include_router(airports.router, dependencies=protected)
    app.include_router(airlines.router, dependencies=protected)
    app.include_router(airplanes.router, dependencies=protected)
    app.include_router(flights.router, dependencies=protected)
    app.include_router(tickets.router, dependencies=protected)
    return app


app = create_app()
