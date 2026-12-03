import asyncio
import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from airport.application.orders import OrderService
from airport.infrastructure.db.base import session_factory
from airport.infrastructure.repositories.flights import SqlTicketRepository
from airport.infrastructure.repositories.orders import SqlOrderRepository

logger = logging.getLogger(__name__)


async def expire_overdue_once(sessions: async_sessionmaker[AsyncSession] = session_factory) -> int:
    """One round: close the overdue orders and return how many were closed."""
    # A fresh session per round: this is not tied to any HTTP request.
    async with sessions() as session:
        service = OrderService(SqlOrderRepository(session), SqlTicketRepository(session))
        return await service.expire_overdue()


async def expire_orders_forever(
    interval_seconds: float,
    expire_once: Callable[[], Awaitable[int]] = expire_overdue_once,
) -> None:
    """Every N seconds close overdue orders, so abandoned seats return to sale (no Celery).

    expire_once is a parameter only so tests can replace the round with a fake one.
    """
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            closed = await expire_once()
            if closed:
                logger.info("Expired %s overdue orders", closed)
        except Exception:
            # One failed round (e.g. the database restarted) must not kill the loop.
            logger.exception("Expiring overdue orders failed")
