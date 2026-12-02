from fastapi import APIRouter

from airport.api.dependencies import TicketServiceDep
from airport.api.schemas.flights import TicketOut
from airport.domain.flights.entities import Ticket

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("/{ticket_id}", response_model=TicketOut)
async def get_ticket(ticket_id: int, service: TicketServiceDep) -> Ticket:
    return await service.get(ticket_id)
