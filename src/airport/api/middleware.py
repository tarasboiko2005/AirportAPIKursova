import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from fastapi import FastAPI, Request, Response

from airport.infrastructure.request_log import RequestLogWriter

logger = logging.getLogger(__name__)

# Uptime checks hit this every few seconds and would drown the useful rows.
UNLOGGED_PATHS = {"/health"}


def add_request_logging(app: FastAPI, writer: RequestLogWriter) -> None:
    @app.middleware("http")
    async def log_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path in UNLOGGED_PATHS:
            return await call_next(request)

        created_at = datetime.now(UTC)
        started = time.perf_counter()
        status_code = 500  # what the client gets if the handler crashes
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            try:
                await writer.write(
                    # Set by the API key check; missing when the request had no valid key.
                    api_key_id=getattr(request.state, "api_key_id", None),
                    method=request.method,
                    path=request.url.path,  # no query string: it may carry personal data
                    status_code=status_code,
                    duration_ms=round((time.perf_counter() - started) * 1000, 2),
                    created_at=created_at,
                )
            except Exception:
                # A broken log must never break the answer the client is waiting for.
                logger.exception("Could not write the request log")
