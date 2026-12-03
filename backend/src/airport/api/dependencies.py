from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from airport.application.airlines import AirlineService, AirplaneService
from airport.application.assistant import AssistantModel, AssistantService, UnconfiguredModel
from airport.application.clients import ApiClientRepository
from airport.application.flights import FlightService, TicketService
from airport.application.geography import AirportService, CountryService
from airport.application.orders import OrderService
from airport.application.payments import PaymentGateway, PaymentService
from airport.application.rate_limit import RateLimiter
from airport.application.readiness import ReadinessService
from airport.application.usage import UsageService
from airport.application.weather import WeatherProvider, WeatherService
from airport.config import get_settings
from airport.domain.clients.entities import ApiClient
from airport.domain.errors import ServiceUnavailableError
from airport.infrastructure.api_keys import SqlApiClientRepository
from airport.infrastructure.db.base import session_factory
from airport.infrastructure.gemini import GeminiModel
from airport.infrastructure.open_meteo import OpenMeteoGateway
from airport.infrastructure.probes import DatabaseProbe, RedisProbe
from airport.infrastructure.rate_limit import RedisRateLimiter
from airport.infrastructure.repositories.airlines import SqlAirlineRepository, SqlAirplaneRepository
from airport.infrastructure.repositories.flights import SqlFlightRepository, SqlTicketRepository
from airport.infrastructure.repositories.geography import SqlAirportRepository, SqlCountryRepository
from airport.infrastructure.repositories.orders import SqlOrderRepository
from airport.infrastructure.repositories.payments import SqlPaymentRepository
from airport.infrastructure.repositories.usage import SqlUsageRepository
from airport.infrastructure.stripe_gateway import StripeGateway
from airport.infrastructure.weather_cache import CachedWeatherProvider

# auto_error=False: by default FastAPI answers with its own error for a missing header,
# but we want one consistent 401 for both "missing" and "wrong" keys.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_client_repository(session: SessionDep) -> ApiClientRepository:
    return SqlApiClientRepository(session)


async def require_api_key(
    request: Request,
    clients: Annotated[ApiClientRepository, Depends(get_client_repository)],
    key: Annotated[str | None, Depends(api_key_header)],
) -> ApiClient:
    """Return the client owning the key, or raise 401 if it is missing, wrong or disabled."""
    client = await clients.find_by_key(key) if key else None
    if client is None:
        # The same message for every failure, so it does not reveal which keys exist.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
    # The request log middleware reads this after the response is ready (the key itself is
    # never stored, only the client id).
    request.state.api_key_id = client.id
    return client


ClientDep = Annotated[ApiClient, Depends(require_api_key)]


@lru_cache
def get_redis() -> Redis:
    # Short timeouts: if Redis hangs, the limiter gives up quickly and lets the request through.
    # Redis is on the local network, so a healthy answer takes a few milliseconds.
    return Redis.from_url(get_settings().redis_url, socket_timeout=0.3, socket_connect_timeout=0.3)


@lru_cache
def get_rate_limiter() -> RateLimiter:
    return RedisRateLimiter(get_redis(), limit=get_settings().rate_limit_per_minute)


def get_usage_service(session: SessionDep) -> UsageService:
    return UsageService(SqlUsageRepository(session))


UsageServiceDep = Annotated[UsageService, Depends(get_usage_service)]


def get_readiness_service() -> ReadinessService:
    return ReadinessService(DatabaseProbe(session_factory), RedisProbe(get_redis()))


ReadinessServiceDep = Annotated[ReadinessService, Depends(get_readiness_service)]


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]


async def enforce_rate_limit(
    request: Request,
    client: ClientDep,
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> None:
    """Count the request against the client's limit. Runs after the key check, so only valid
    keys are counted and a client cannot use up somebody else's allowance."""
    result = await limiter.hit(client.id, client.rate_limit_per_minute)
    # The rate limit middleware turns this into X-RateLimit-* headers on whatever answer the
    # request ends with (success, 404, 422 or this 429).
    request.state.rate_limit = result
    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(result.retry_after)},
        )


# Services are built per request: they only wrap the request's database session.
def get_country_service(session: SessionDep) -> CountryService:
    return CountryService(SqlCountryRepository(session))


CountryServiceDep = Annotated[CountryService, Depends(get_country_service)]


def get_airport_service(session: SessionDep) -> AirportService:
    return AirportService(SqlAirportRepository(session), SqlCountryRepository(session))


AirportServiceDep = Annotated[AirportService, Depends(get_airport_service)]


def get_airline_service(session: SessionDep) -> AirlineService:
    return AirlineService(SqlAirlineRepository(session))


AirlineServiceDep = Annotated[AirlineService, Depends(get_airline_service)]


def get_airplane_service(session: SessionDep) -> AirplaneService:
    return AirplaneService(SqlAirplaneRepository(session), SqlAirlineRepository(session))


AirplaneServiceDep = Annotated[AirplaneService, Depends(get_airplane_service)]


def get_flight_service(session: SessionDep) -> FlightService:
    return FlightService(
        SqlFlightRepository(session),
        SqlTicketRepository(session),
        SqlAirportRepository(session),
        SqlAirplaneRepository(session),
    )


FlightServiceDep = Annotated[FlightService, Depends(get_flight_service)]


def get_ticket_service(session: SessionDep) -> TicketService:
    return TicketService(SqlTicketRepository(session))


TicketServiceDep = Annotated[TicketService, Depends(get_ticket_service)]


def get_order_service(session: SessionDep) -> OrderService:
    return OrderService(SqlOrderRepository(session), SqlTicketRepository(session))


OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]


@lru_cache
def get_weather_provider() -> WeatherProvider:
    # One shared instance for the whole process, otherwise every request would get an empty cache.
    return CachedWeatherProvider(OpenMeteoGateway(), get_settings().weather_cache_seconds)


def get_weather_service(
    session: SessionDep, provider: Annotated[WeatherProvider, Depends(get_weather_provider)]
) -> WeatherService:
    return WeatherService(SqlAirportRepository(session), provider)


WeatherServiceDep = Annotated[WeatherService, Depends(get_weather_service)]


def get_payment_gateway() -> PaymentGateway:
    settings = get_settings()
    if not settings.stripe_secret_key:
        raise ServiceUnavailableError("Payments are not configured")
    return StripeGateway(
        settings.stripe_secret_key, settings.payment_success_url, settings.payment_cancel_url
    )


PaymentGatewayDep = Annotated[PaymentGateway, Depends(get_payment_gateway)]


def get_payment_service(session: SessionDep, gateway: PaymentGatewayDep) -> PaymentService:
    orders = OrderService(SqlOrderRepository(session), SqlTicketRepository(session))
    return PaymentService(SqlPaymentRepository(session), orders, gateway)


PaymentServiceDep = Annotated[PaymentService, Depends(get_payment_service)]


class AssistantRuntime:
    """What the chat WebSocket needs. A connection lives for minutes, so it cannot keep one
    database session for its whole life: a session is opened per question instead."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        model: AssistantModel,
        weather_provider: WeatherProvider,
    ) -> None:
        self._sessions = sessions
        self._model = model
        self._weather_provider = weather_provider

    async def authenticate(self, key: str) -> ApiClient | None:
        async with self._sessions() as session:
            return await SqlApiClientRepository(session).find_by_key(key)

    @asynccontextmanager
    async def open_service(self) -> AsyncIterator[AssistantService]:
        async with self._sessions() as session:
            airports = SqlAirportRepository(session)
            yield AssistantService(
                self._model,
                FlightService(
                    SqlFlightRepository(session),
                    SqlTicketRepository(session),
                    airports,
                    SqlAirplaneRepository(session),
                ),
                AirportService(airports, SqlCountryRepository(session)),
                WeatherService(airports, self._weather_provider),
                OrderService(SqlOrderRepository(session), SqlTicketRepository(session)),
            )


@lru_cache
def get_assistant_runtime() -> AssistantRuntime:
    settings = get_settings()
    model: AssistantModel = (
        GeminiModel(settings.gemini_api_key, settings.gemini_model)
        if settings.gemini_api_key
        else UnconfiguredModel()
    )
    return AssistantRuntime(session_factory, model, get_weather_provider())


AssistantRuntimeDep = Annotated[AssistantRuntime, Depends(get_assistant_runtime)]
