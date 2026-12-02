from dataclasses import dataclass


@dataclass
class Country:
    name: str
    code: str  # ISO 3166-1 alpha-2, e.g. "UA"
    id: int | None = None


@dataclass
class Airport:
    name: str
    iata_code: str  # 3 letters, e.g. "KBP"
    city: str
    country_id: int
    # Coordinates are needed to ask the weather service about this airport.
    latitude: float
    longitude: float
    id: int | None = None
