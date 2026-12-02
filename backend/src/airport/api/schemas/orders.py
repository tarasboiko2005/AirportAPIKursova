from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from airport.api.schemas.flights import TicketOut
from airport.domain.orders.entities import OrderStatus


class OrderIn(BaseModel):
    ticket_ids: list[int] = Field(min_length=1, max_length=20)


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: OrderStatus
    total_price: Decimal
    created_at: datetime
    expires_at: datetime
    # Empty once the order is cancelled or expired: its seats were given back.
    tickets: list[TicketOut]
