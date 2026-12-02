from fastapi import FastAPI

from airport.api.errors import register_error_handlers
from airport.api.routers import health, version


def create_app() -> FastAPI:
    app = FastAPI(title="Airport API")
    register_error_handlers(app)
    # Service routers are mounted without the API key check.
    app.include_router(health.router)
    app.include_router(version.router)
    return app


app = create_app()
