from dataclasses import dataclass


@dataclass
class Country:
    name: str
    code: str  # ISO 3166-1 alpha-2, e.g. "UA"
    id: int | None = None
