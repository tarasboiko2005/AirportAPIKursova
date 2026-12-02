"""Sample data for local development and demos. All airlines and planes are made up."""

from dataclasses import dataclass
from datetime import time
from decimal import Decimal

# (name, ISO code)
COUNTRIES = [
    ("Ukraine", "UA"),
    ("Poland", "PL"),
    ("Germany", "DE"),
    ("United Kingdom", "GB"),
    ("France", "FR"),
    ("Spain", "ES"),
]

# (name, IATA code, city, country code, latitude, longitude). Coordinates feed the weather endpoint.
AIRPORTS = [
    ("Boryspil International Airport", "KBP", "Kyiv", "UA", 50.3450, 30.8947),
    ("Lviv Danylo Halytskyi Airport", "LWO", "Lviv", "UA", 49.8125, 23.9561),
    ("Warsaw Chopin Airport", "WAW", "Warsaw", "PL", 52.1657, 20.9671),
    ("John Paul II Airport Krakow", "KRK", "Krakow", "PL", 50.0777, 19.7848),
    ("Berlin Brandenburg Airport", "BER", "Berlin", "DE", 52.3667, 13.5033),
    ("Frankfurt Airport", "FRA", "Frankfurt", "DE", 50.0379, 8.5622),
    ("London Heathrow Airport", "LHR", "London", "GB", 51.4700, -0.4543),
    ("Paris Charles de Gaulle Airport", "CDG", "Paris", "FR", 49.0097, 2.5479),
    ("Barcelona El Prat Airport", "BCN", "Barcelona", "ES", 41.2974, 2.0833),
]

# (name, IATA code)
AIRLINES = [
    ("Blue Sky Airlines", "BS"),
    ("Nordic Wings", "NW"),
    ("Sun Air", "SA"),
]

# (registration, model, airline code, seats). Seats are 6 per row, so 30 seats is 5 rows.
AIRPLANES = [
    ("DM-A01", "Airbus A320", "BS", 60),
    ("DM-A02", "Airbus A320", "BS", 60),
    ("DM-B01", "Boeing 737-800", "NW", 48),
    ("DM-B02", "Boeing 737-800", "NW", 48),
    ("DM-E01", "Embraer E190", "SA", 30),
    ("DM-E02", "Embraer E190", "SA", 30),
    ("DM-E03", "Embraer E190", "SA", 30),
]


@dataclass(frozen=True)
class RouteSpec:
    flight_number: str
    origin: str  # IATA code
    destination: str  # IATA code
    registration: str
    departs: time  # UTC
    minutes: int  # flight duration
    price: Decimal


# Every plane flies there in the morning and back in the afternoon, so one plane never has two
# overlapping flights. The same schedule repeats every day (see seed.py).
ROUTES = [
    RouteSpec("BS101", "KBP", "WAW", "DM-A01", time(6, 0), 100, Decimal("89.00")),
    RouteSpec("BS102", "WAW", "KBP", "DM-A01", time(12, 0), 100, Decimal("92.00")),
    RouteSpec("BS201", "KBP", "FRA", "DM-A02", time(5, 30), 190, Decimal("149.00")),
    RouteSpec("BS202", "FRA", "KBP", "DM-A02", time(12, 0), 190, Decimal("155.00")),
    RouteSpec("NW301", "WAW", "LHR", "DM-B01", time(9, 0), 160, Decimal("120.00")),
    RouteSpec("NW302", "LHR", "WAW", "DM-B01", time(15, 0), 160, Decimal("125.00")),
    RouteSpec("NW401", "KBP", "BER", "DM-B02", time(6, 30), 150, Decimal("135.00")),
    RouteSpec("NW402", "BER", "KBP", "DM-B02", time(13, 0), 150, Decimal("138.00")),
    RouteSpec("SA501", "LWO", "KRK", "DM-E01", time(8, 0), 60, Decimal("49.00")),
    RouteSpec("SA502", "KRK", "LWO", "DM-E01", time(14, 0), 60, Decimal("52.00")),
    RouteSpec("SA601", "FRA", "CDG", "DM-E02", time(10, 0), 75, Decimal("79.00")),
    RouteSpec("SA602", "CDG", "FRA", "DM-E02", time(16, 0), 75, Decimal("81.00")),
    RouteSpec("SA701", "BCN", "CDG", "DM-E03", time(7, 30), 110, Decimal("95.00")),
    RouteSpec("SA702", "CDG", "BCN", "DM-E03", time(13, 30), 110, Decimal("98.00")),
]

# How many days ahead (starting tomorrow) get flights.
DAYS_AHEAD = 7
