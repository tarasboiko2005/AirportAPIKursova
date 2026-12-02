from fastapi import FastAPI

from airport.api.routers import health


def create_app() -> FastAPI:
    app = FastAPI(title="Airport API")
    # Службові роутери підключаються без перевірки ключа.
    app.include_router(health.router)
    return app


app = create_app()
