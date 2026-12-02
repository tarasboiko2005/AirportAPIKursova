from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from airport.application.payments import CheckoutSession, CheckoutSessionState
from airport.domain.errors import ServiceUnavailableError
from airport.domain.geography.weather import Weather


@dataclass
class FakeStripeSession:
    order_id: int
    amount: Decimal
    paid: bool = False
    expired: bool = False


class FakeGateway:
    """Stands in for Stripe: tests decide when a session is paid or expired."""

    def __init__(self) -> None:
        self.sessions: dict[str, FakeStripeSession] = {}
        self.is_down = False

    async def create_checkout_session(
        self, order_id: int, amount: Decimal, description: str
    ) -> CheckoutSession:
        self._fail_if_down()
        session_id = f"cs_test_{len(self.sessions) + 1}"
        self.sessions[session_id] = FakeStripeSession(order_id, amount)
        return CheckoutSession(id=session_id, url=f"https://stripe.test/pay/{session_id}")

    async def get_session_state(self, session_id: str) -> CheckoutSessionState:
        self._fail_if_down()
        session = self.sessions[session_id]
        return CheckoutSessionState(paid=session.paid, expired=session.expired)

    def _fail_if_down(self) -> None:
        if self.is_down:
            raise ServiceUnavailableError("Payment provider is unavailable")


class FakeWeatherProvider:
    """Stands in for Open-Meteo: returns fixed weather and remembers where it was asked."""

    def __init__(self) -> None:
        self.requests: list[tuple[float, float]] = []
        self.is_down = False

    async def get_current(self, latitude: float, longitude: float) -> Weather:
        self.requests.append((latitude, longitude))
        if self.is_down:
            raise ServiceUnavailableError("Weather service is unavailable")
        return Weather(
            temperature_c=-3.5,
            wind_speed_kmh=14.0,
            weather_code=71,
            observed_at=datetime(2027, 1, 1, 12, 0, tzinfo=UTC),
        )
