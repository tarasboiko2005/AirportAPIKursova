import asyncio
import logging

from airport.application.orders import OrderService
from airport.infrastructure.db.base import session_factory
from airport.infrastructure.repositories.flights import SqlTicketRepository
from airport.infrastructure.repositories.orders import SqlOrderRepository

logger = logging.getLogger(__name__)


async def expire_orders_forever(interval_seconds: int) -> None:
    """Every N seconds close overdue orders, so abandoned seats return to sale (no Celery)."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            # A fresh session per round: this is not tied to any HTTP request.
            async with session_factory() as session:
                service = OrderService(SqlOrderRepository(session), SqlTicketRepository(session))
                closed = await service.expire_overdue()
            if closed:
                logger.info("Expired %s overdue orders", closed)
        except Exception:
            # One failed round (e.g. the database restarted) must not kill the loop.
            logger.exception("Expiring overdue orders failed")
