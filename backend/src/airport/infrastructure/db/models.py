from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from airport.infrastructure.db.base import Base


class ApiKeyModel(Base):
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # Only the SHA-256 hash (64 hex chars) is stored; the raw key never reaches the DB.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # NULL means "use the global RATE_LIMIT_PER_MINUTE".
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CountryModel(Base):
    __tablename__ = "countries"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    code: Mapped[str] = mapped_column(String(2), unique=True)


class AirportModel(Base):
    __tablename__ = "airports"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    iata_code: Mapped[str] = mapped_column(String(3), unique=True)
    city: Mapped[str] = mapped_column(String(100))
    country_id: Mapped[int] = mapped_column(ForeignKey("countries.id"))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)


class AirlineModel(Base):
    __tablename__ = "airlines"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    iata_code: Mapped[str] = mapped_column(String(2), unique=True)


class AirplaneModel(Base):
    __tablename__ = "airplanes"

    id: Mapped[int] = mapped_column(primary_key=True)
    registration: Mapped[str] = mapped_column(String(20), unique=True)
    model: Mapped[str] = mapped_column(String(100))
    airline_id: Mapped[int] = mapped_column(ForeignKey("airlines.id"))
    seats_count: Mapped[int] = mapped_column(Integer)


class FlightModel(Base):
    __tablename__ = "flights"

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_number: Mapped[str] = mapped_column(String(10))
    origin_id: Mapped[int] = mapped_column(ForeignKey("airports.id"))
    destination_id: Mapped[int] = mapped_column(ForeignKey("airports.id"))
    airplane_id: Mapped[int] = mapped_column(ForeignKey("airplanes.id"))
    # Searches are by departure date, so this column gets an index.
    departure_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    arrival_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class TicketModel(Base):
    __tablename__ = "tickets"
    # The database itself guarantees a seat exists once per flight.
    __table_args__ = (UniqueConstraint("flight_id", "seat"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # CASCADE: deleting a flight removes its tickets (the service forbids it if any are taken).
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id", ondelete="CASCADE"))
    seat: Mapped[str] = mapped_column(String(5))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="available")
    # Set while the ticket belongs to a live order; cleared when the seat is released.
    order_id: Mapped[int | None] = mapped_column(
        ForeignKey("orders.id", name="fk_tickets_order_id_orders"), index=True
    )


class OrderModel(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    api_key_id: Mapped[int] = mapped_column(ForeignKey("api_keys.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Stored at booking time: a cancelled order no longer owns tickets to sum up.
    total_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class PaymentModel(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    # Unique: verify looks the payment up by this id, so it must point to exactly one row.
    stripe_session_id: Mapped[str] = mapped_column(String(255), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RequestLogModel(Base):
    __tablename__ = "request_logs"
    # GET /usage asks "this key's requests since yesterday": one index serves both conditions.
    __table_args__ = (Index("ix_request_logs_api_key_id_created_at", "api_key_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # The key's id, never the key itself. NULL for requests without a valid key.
    api_key_id: Mapped[int | None] = mapped_column(ForeignKey("api_keys.id"), index=True)
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(String(255))
    status_code: Mapped[int] = mapped_column(Integer)
    duration_ms: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # The same value the client got in X-Request-ID; NULL for rows from before this column existed.
    request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    # The route template that handled the request, e.g. "/flights/{flight_id}". It groups requests
    # by endpoint (the path holds the concrete id). NULL when no route matched (a 404 for an
    # unknown URL) and for rows from before this column existed.
    route: Mapped[str | None] = mapped_column(String(255))
