import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from airport.api.background import expire_orders_forever
from airport.api.dependencies import enforce_rate_limit
from airport.api.errors import register_error_handlers
from airport.api.middleware import add_rate_limit_headers, add_request_id, add_request_logging
from airport.api.request_id import configure_logging
from airport.api.routers import (
    about,
    airlines,
    airplanes,
    airports,
    assistant,
    countries,
    flights,
    health,
    orders,
    payments,
    tickets,
    usage,
    version,
    weather,
)
from airport.config import get_settings
from airport.infrastructure.db.base import session_factory
from airport.infrastructure.request_log import RequestLogWriter
from airport.version import APP_VERSION


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(expire_orders_forever(get_settings().order_expiry_check_seconds))
    yield
    task.cancel()


def create_app(
    log_session_factory: async_sessionmaker[AsyncSession] = session_factory,
    cors_origins: list[str] | None = None,
) -> FastAPI:
    # The same version as /version, so Swagger does not show a different number.
    app = FastAPI(title="Airport API", version=APP_VERSION, lifespan=lifespan)
    register_error_handlers(app)
    add_request_logging(app, RequestLogWriter(log_session_factory))
    add_rate_limit_headers(app)
    # Outside the logging middleware, so the log can record the id, and outside the limit headers.
    add_request_id(app)
    # Added after the others, so it is the outermost layer: even 401 and 429
    # answers carry CORS headers, otherwise the browser hides them behind a "network error".
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins if cors_origins is not None else get_settings().cors_origin_list,
        allow_methods=["*"],
        # X-Request-ID: a browser may send its own id; without this the preflight would refuse it.
        allow_headers=["X-API-Key", "Content-Type", "X-Request-ID"],
        # The browser lets scripts read only a few headers; these are the ones the frontend may
        # want: when to retry after a 429, and how much of the allowance is left.
        expose_headers=[
            "Retry-After",
            "X-Request-ID",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "X-RateLimit-Reset",
        ],
    )
    # Service routers are mounted without the API key check.
    app.include_router(health.router)
    app.include_router(version.router)
    app.include_router(about.router)
    # The chat checks the API key itself, from its first message (browsers cannot set headers
    # on a WebSocket), so it is not under the HTTP key check.
    app.include_router(assistant.router)

    # Every business router requires a valid X-API-Key and is rate limited per key.
    protected = [Depends(enforce_rate_limit)]
    app.include_router(countries.router, dependencies=protected)
    app.include_router(airports.router, dependencies=protected)
    app.include_router(airlines.router, dependencies=protected)
    app.include_router(airplanes.router, dependencies=protected)
    app.include_router(flights.router, dependencies=protected)
    app.include_router(tickets.router, dependencies=protected)
    app.include_router(orders.router, dependencies=protected)
    app.include_router(payments.router, dependencies=protected)
    app.include_router(weather.router, dependencies=protected)
    app.include_router(usage.router, dependencies=protected)
    return app


configure_logging()
app = create_app()
