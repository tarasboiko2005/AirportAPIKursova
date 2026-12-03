import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from airport.api.request_id import choose_request_id, current_request_id
from airport.application.rate_limit import RateLimitResult
from airport.application.request_log import RequestLog

logger = logging.getLogger(__name__)

# Uptime checks hit this every few seconds and would drown the useful rows.
UNLOGGED_PATHS = {"/health", "/health/ready"}


def add_request_id(app: FastAPI) -> None:
    """Give every request an id, return it in X-Request-ID and put it into the logs.

    The id lets a client quote one exact request when reporting a problem, and lets us find that
    request in the log. A well formed id sent by the client is kept, so one id can follow a call
    through several systems.
    """

    @app.middleware("http")
    async def request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = choose_request_id(request.headers.get("X-Request-ID"))
        # The request log middleware (further in) reads this from request.state.
        request.state.request_id = request_id
        token = current_request_id.set(request_id)
        try:
            try:
                response = await call_next(request)
            except Exception:
                # An unexpected bug. Answered here, not left to the server, so that this answer
                # also carries the id (the client can quote it) and the traceback is logged with it.
                logger.exception("Unhandled error while handling the request")
                response = JSONResponse(
                    status_code=500, content={"detail": "Internal server error"}
                )
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            current_request_id.reset(token)


def add_rate_limit_headers(app: FastAPI) -> None:
    """Tell the client how much of its allowance is left, on every answer of a limited endpoint.

    A middleware (not the dependency itself) because headers set in a dependency are lost when
    the answer is an error such as 404 or 422, and clients want the numbers on those too.
    """

    @app.middleware("http")
    async def rate_limit_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        # Set by the rate limit dependency. Missing on service endpoints and on 401 (the limit
        # never ran), and its limit is None when Redis was down: then there is nothing to say.
        result: RateLimitResult | None = getattr(request.state, "rate_limit", None)
        if result is not None and result.limit is not None:
            response.headers["X-RateLimit-Limit"] = str(result.limit)
            response.headers["X-RateLimit-Remaining"] = str(result.remaining)
            response.headers["X-RateLimit-Reset"] = str(result.reset)
        return response


def add_request_logging(app: FastAPI, writer: RequestLog) -> None:
    @app.middleware("http")
    async def log_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path in UNLOGGED_PATHS:
            return await call_next(request)

        created_at = datetime.now(UTC)
        started = time.perf_counter()
        status_code = 500  # what the client gets if the handler crashes
        route: str | None = None
        try:
            response = await call_next(request)
            status_code = response.status_code
            # The router stores the matched route in the request scope while handling it.
            route = getattr(request.scope.get("route"), "path", None)
            return response
        finally:
            try:
                await writer.write(
                    # Set by the API key check; missing when the request had no valid key.
                    api_key_id=getattr(request.state, "api_key_id", None),
                    request_id=getattr(request.state, "request_id", None),
                    route=route,
                    method=request.method,
                    path=request.url.path,  # no query string: it may carry personal data
                    status_code=status_code,
                    duration_ms=round((time.perf_counter() - started) * 1000, 2),
                    created_at=created_at,
                )
            except Exception:
                # A broken log must never break the answer the client is waiting for.
                logger.exception("Could not write the request log")
