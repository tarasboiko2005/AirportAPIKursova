from fastapi import FastAPI

from airport.api.routers import health, version


def create_app() -> FastAPI:
    app = FastAPI(title="Airport API")
    # Service routers are mounted without the API key check.
    app.include_router(health.router)
    app.include_router(version.router)
    return app


app = create_app()
