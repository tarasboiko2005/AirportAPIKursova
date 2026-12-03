import logging
import re
import uuid
from contextvars import ContextVar
from typing import Any

# What a client-supplied X-Request-ID may look like. Short and plain, because the value is echoed
# in a response header, written to the log and stored in the database: anything else (newlines,
# very long strings) is not trusted and gets replaced.
VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")

# Holds the id of the request being handled. A ContextVar (not a global) because many requests
# run at once and each one must see only its own id.
current_request_id: ContextVar[str | None] = ContextVar("current_request_id", default=None)


def choose_request_id(client_value: str | None) -> str:
    """Keep the client's id when it is well formed, otherwise make a new random one."""
    if client_value is not None and VALID_REQUEST_ID.fullmatch(client_value):
        return client_value
    return str(uuid.uuid4())


def configure_logging() -> None:
    """Put the request id into every log line of the application."""
    old_factory = logging.getLogRecordFactory()

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = old_factory(*args, **kwargs)
        # "-" outside a request (startup, the background expiry loop).
        record.request_id = current_request_id.get() or "-"
        return record

    logging.setLogRecordFactory(factory)
    # Does nothing if logging is already configured (e.g. by a test runner).
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s",
    )
    # Our own loggers speak at INFO; libraries such as httpx stay at WARNING, because their INFO
    # lines contain full URLs.
    logging.getLogger("airport").setLevel(logging.INFO)
