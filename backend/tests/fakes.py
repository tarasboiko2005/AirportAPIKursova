from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from redis.exceptions import ConnectionError as RedisConnectionError

from airport.application.assistant import Message, ToolCall, ToolSpec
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


class FakePipeline:
    """The small part of a Redis pipeline the rate limiter uses (INCR and EXPIRE ... NX)."""

    def __init__(self, redis: "FakeRedis") -> None:
        self._redis = redis
        self._commands: list[tuple] = []

    async def __aenter__(self) -> "FakePipeline":
        return self

    async def __aexit__(self, *exc_info: object) -> bool:
        return False

    def incr(self, key: str) -> "FakePipeline":
        self._commands.append(("incr", key))
        return self

    def expire(self, key: str, seconds: int, nx: bool = False) -> "FakePipeline":
        self._commands.append(("expire", key, seconds, nx))
        return self

    async def execute(self) -> list[int]:
        if self._redis.is_down:
            raise RedisConnectionError("Redis is down")
        results = []
        for command in self._commands:
            if command[0] == "incr":
                self._redis.counters[command[1]] = self._redis.counters.get(command[1], 0) + 1
                results.append(self._redis.counters[command[1]])
            else:
                _, key, seconds, nx = command
                if nx and key in self._redis.ttls:
                    results.append(0)  # real Redis also refuses: the key already has a lifetime
                else:
                    self._redis.ttls[key] = seconds
                    results.append(1)
        return results


class FakeRedis:
    def __init__(self) -> None:
        self.counters: dict[str, int] = {}
        self.ttls: dict[str, int] = {}
        self.is_down = False

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        return FakePipeline(self)

    async def ping(self) -> bool:
        if self.is_down:
            raise RedisConnectionError("Redis is down")
        return True


class FakeClock:
    """A clock the test moves by hand."""

    def __init__(self, now: float = 6015.0) -> None:  # 15 seconds into minute number 100
        self.now = now

    def __call__(self) -> float:
        return self.now


class FakeAssistantModel:
    """Stands in for Gemini: replies from a script, and remembers what it was asked."""

    def __init__(self) -> None:
        self.replies: list[Message | Exception] = []
        self.calls: list[list[Message]] = []  # the chat as the model saw it, one entry per call

    async def generate(
        self, system_prompt: str, history: list[Message], tools: list[ToolSpec]
    ) -> Message:
        self.calls.append(list(history))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def says(text: str) -> Message:
    return Message(role="model", text=text)


def asks(name: str, **args: object) -> Message:
    return Message(role="model", tool_calls=[ToolCall(name, dict(args))])
