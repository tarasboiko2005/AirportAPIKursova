from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from airport.domain.errors import ConflictError, NotFoundError


def register_error_handlers(app: FastAPI) -> None:
    # The domain knows nothing about HTTP, so the mapping to status codes lives here.
    @app.exception_handler(NotFoundError)
    async def handle_not_found(request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ConflictError)
    async def handle_conflict(request: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})
