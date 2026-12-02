"""The AI assistant: a chat where a language model can look things up, but never change them.

The model is only an adviser. It cannot touch the database: it asks for one of the tools
below, this service runs the tool through the ordinary application services and gives the
result back to the model, which then writes the answer.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, Protocol

from airport.application.flights import FlightService
from airport.application.geography import AirportService
from airport.application.orders import OrderService
from airport.application.weather import WeatherService
from airport.domain.errors import DomainError, ServiceUnavailableError
from airport.domain.flights.entities import TicketStatus

# How many "model asks for a tool, we answer" rounds one question may take.
MAX_TOOL_ROUNDS = 4
# Older questions are forgotten, so a long chat cannot grow without limit.
MAX_REMEMBERED_QUESTIONS = 8

SYSTEM_PROMPT = (
    "You are the assistant of an airport ticket service. Answer briefly and in English. "
    "Use the tools to look up flights, free seats, airport weather and the customer's own "
    "orders, and never guess data you can look up. You can only read information: you cannot "
    "book, pay or cancel, so tell the customer to use the website for that. "
    "All times are UTC and all prices are in US dollars."
)


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass
class ToolResult:
    name: str
    result: dict[str, Any]


@dataclass
class Message:
    """One entry of the conversation: a question, an answer, or the result of tools."""

    role: Literal["user", "model", "tool"]
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)  # a model message may ask for tools
    tool_results: list[ToolResult] = field(default_factory=list)  # a "tool" message answers them
    # The provider's own copy of a model message. Gemini wants it sent back unchanged
    # (it contains "thought signatures"), so we keep it without looking inside.
    provider_data: Any = None


@dataclass(frozen=True)
class ToolParam:
    name: str
    type: Literal["string", "integer"]
    description: str
    required: bool = False


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    params: tuple[ToolParam, ...] = ()


class AssistantModel(Protocol):
    async def generate(
        self, system_prompt: str, history: list[Message], tools: list[ToolSpec]
    ) -> Message:
        """The next model message. Raises ServiceUnavailableError if the model cannot answer."""
        ...


class UnconfiguredModel:
    """Used when there is no model key, so the chat explains it instead of crashing."""

    async def generate(
        self, system_prompt: str, history: list[Message], tools: list[ToolSpec]
    ) -> Message:
        raise ServiceUnavailableError("The assistant is not configured on this server")


# Note what is missing: no tool takes a client or key. Whose data is shown is decided by the
# connection (see AssistantService.answer), never by what the model writes.
TOOLS = [
    ToolSpec(
        "search_flights",
        "Search upcoming flights. All parameters are optional filters.",
        (
            ToolParam("origin", "string", "IATA code of the departure airport, e.g. KBP"),
            ToolParam("destination", "string", "IATA code of the arrival airport, e.g. WAW"),
            ToolParam("date", "string", "Departure day (UTC) as YYYY-MM-DD"),
        ),
    ),
    ToolSpec(
        "get_free_seats",
        "List the seats that are still available on one flight.",
        (ToolParam("flight_id", "integer", "Flight id from search_flights", required=True),),
    ),
    ToolSpec(
        "get_airport_weather",
        "Current weather at an airport.",
        (ToolParam("iata", "string", "IATA code of the airport, e.g. LHR", required=True),),
    ),
    ToolSpec("get_my_orders", "The orders of the customer who is chatting (most recent 10)."),
]


def _text_arg(args: dict[str, Any], name: str) -> str | None:
    value = args.get(name)
    return value.strip() if isinstance(value, str) and value.strip() else None


def _integer_arg(args: dict[str, Any], name: str) -> int | None:
    value = args.get(name)
    # JSON numbers may arrive as 5.0
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class AssistantService:
    def __init__(
        self,
        model: AssistantModel,
        flights: FlightService,
        airports: AirportService,
        weather: WeatherService,
        orders: OrderService,
    ) -> None:
        self._model = model
        self._flights = flights
        self._airports = airports
        self._weather = weather
        self._orders = orders

    async def answer(self, client_id: int, history: list[Message], question: str) -> str:
        """Answer one question. `history` is the chat so far and is extended on success.

        `client_id` comes from the authenticated connection. It is passed to the tools here,
        so the model has no way to look at somebody else's data.
        """
        # Work on a copy: if anything fails half way, the stored chat is left as it was.
        # Trimmed before the model is asked, so it sees at most MAX_REMEMBERED_QUESTIONS questions
        # (the new one included).
        working = _forget_old([*history, Message(role="user", text=question)])
        for _ in range(MAX_TOOL_ROUNDS + 1):
            reply = await self._model.generate(SYSTEM_PROMPT, working, TOOLS)
            working.append(reply)
            if not reply.tool_calls:
                history[:] = working
                return reply.text or "I could not find an answer to that."
            results = [
                ToolResult(call.name, await self._run_tool(call, client_id))
                for call in reply.tool_calls
            ]
            working.append(Message(role="tool", tool_results=results))
        raise ServiceUnavailableError("The assistant needed too many steps, try a simpler question")

    async def _run_tool(self, call: ToolCall, client_id: int) -> dict[str, Any]:
        try:
            if call.name == "search_flights":
                return await self._search_flights(call.args)
            if call.name == "get_free_seats":
                return await self._free_seats(call.args)
            if call.name == "get_airport_weather":
                return await self._airport_weather(call.args)
            if call.name == "get_my_orders":
                return await self._my_orders(client_id)
            return {"error": f"Unknown tool {call.name}"}
        except DomainError as error:
            # A wrong id or a failing weather source is information for the model, not a crash.
            return {"error": str(error)}

    async def _search_flights(self, args: dict[str, Any]) -> dict[str, Any]:
        day = None
        if (raw_date := _text_arg(args, "date")) is not None:
            try:
                day = date.fromisoformat(raw_date)
            except ValueError:
                return {"error": "date must look like 2027-01-31"}

        origin = _text_arg(args, "origin")
        destination = _text_arg(args, "destination")
        flights = await self._flights.list_all(
            10,
            0,
            # The HTTP search upper-cases codes in its router; here the model may write "kbp".
            origin_iata=origin.upper() if origin else None,
            destination_iata=destination.upper() if destination else None,
            departure_date=day,
        )
        airports = {
            airport.id: airport.iata_code for airport in await self._airports.list_all(1000, 0)
        }
        return {
            "flights": [
                {
                    "flight_id": flight.id,
                    "flight_number": flight.flight_number,
                    "from": airports.get(flight.origin_id),
                    "to": airports.get(flight.destination_id),
                    "departs_utc": flight.departure_time.isoformat(),
                    "arrives_utc": flight.arrival_time.isoformat(),
                    "price_usd": str(flight.price),
                }
                for flight in flights
            ]
        }

    async def _free_seats(self, args: dict[str, Any]) -> dict[str, Any]:
        flight_id = _integer_arg(args, "flight_id")
        if flight_id is None:
            return {"error": "flight_id must be a whole number"}
        seats = await self._flights.list_tickets(flight_id, TicketStatus.AVAILABLE, 200, 0)
        return {
            "flight_id": flight_id,
            "free_seats_count": len(seats),
            "free_seats": [ticket.seat for ticket in seats],
            "price_usd": str(seats[0].price) if seats else None,
        }

    async def _airport_weather(self, args: dict[str, Any]) -> dict[str, Any]:
        iata = _text_arg(args, "iata")
        if iata is None:
            return {"error": "iata is required"}
        found = await self._weather.get_for_airport(iata.upper())
        return {
            "airport": found.airport.iata_code,
            "city": found.airport.city,
            "temperature_c": found.weather.temperature_c,
            "wind_speed_kmh": found.weather.wind_speed_kmh,
            "conditions": found.weather.description,
            "observed_at_utc": found.weather.observed_at.isoformat(),
        }

    async def _my_orders(self, client_id: int) -> dict[str, Any]:
        orders = await self._orders.list_for_client(client_id, 10, 0)
        return {
            "orders": [
                {
                    "order_id": order.id,
                    "status": order.status.value,
                    "total_usd": str(order.total_price),
                    "pay_before_utc": order.expires_at.isoformat(),
                    "seats": [ticket.seat for ticket in order.tickets],
                    "flight_id": order.tickets[0].flight_id if order.tickets else None,
                }
                for order in orders
            ]
        }


def _forget_old(messages: list[Message]) -> list[Message]:
    """Keep only the last few questions (with everything that followed them)."""
    question_positions = [i for i, message in enumerate(messages) if message.role == "user"]
    if len(question_positions) <= MAX_REMEMBERED_QUESTIONS:
        return messages
    # Cutting right before a question never separates a tool request from its result.
    return messages[question_positions[-MAX_REMEMBERED_QUESTIONS] :]
