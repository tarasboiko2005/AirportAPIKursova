from typing import Annotated, Any

from pydantic import BeforeValidator, StringConstraints


def _strip_and_upper(value: Any) -> Any:
    # Runs before the pattern check (StringConstraints.to_upper would run after it),
    # so clients can send "ua" and still get "UA".
    return value.strip().upper() if isinstance(value, str) else value


CountryCode = Annotated[
    str, BeforeValidator(_strip_and_upper), StringConstraints(pattern=r"^[A-Z]{2}$")
]
AirportIata = Annotated[
    str, BeforeValidator(_strip_and_upper), StringConstraints(pattern=r"^[A-Z]{3}$")
]
AirlineIata = Annotated[
    str, BeforeValidator(_strip_and_upper), StringConstraints(pattern=r"^[A-Z0-9]{2}$")
]
