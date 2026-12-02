from datetime import UTC, datetime

import pytest

from airport.domain.geography.weather import Weather


def make_weather(code: int) -> Weather:
    return Weather(
        temperature_c=3.5,
        wind_speed_kmh=12.0,
        weather_code=code,
        observed_at=datetime(2027, 1, 1, 12, 0, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("code", "text"),
    [(0, "Clear sky"), (3, "Overcast"), (63, "Rain"), (75, "Heavy snow"), (95, "Thunderstorm")],
)
def test_weather_code_is_described_in_words(code: int, text: str) -> None:
    assert make_weather(code).description == text


def test_unknown_weather_code_does_not_break() -> None:
    assert make_weather(1234).description == "Unknown"
