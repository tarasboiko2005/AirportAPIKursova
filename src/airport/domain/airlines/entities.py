from dataclasses import dataclass


@dataclass
class Airline:
    name: str
    iata_code: str  # 2 characters, e.g. "PS"
    id: int | None = None


@dataclass
class Airplane:
    registration: str  # unique tail number, e.g. "UR-PSA"
    model: str
    airline_id: int
    seats_count: int
    id: int | None = None
