from datetime import datetime

from pydantic import BaseModel


class EndpointUsageOut(BaseModel):
    method: str
    endpoint: str
    requests: int


class UsageOut(BaseModel):
    since: datetime
    total_requests: int
    # JSON object keys are strings, so the status codes are too ("200": 41).
    by_status: dict[str, int]
    top_endpoints: list[EndpointUsageOut]
    average_duration_ms: float | None
    last_request_at: datetime | None
