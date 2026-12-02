import pytest
from pydantic import ValidationError

from airport.config import Settings

LIVE_KEY = "sk_live_" + "x" * 24


@pytest.mark.parametrize("key", ["sk_test_abc123", "rk_test_abc123", ""])
def test_test_mode_and_empty_stripe_keys_are_accepted(key: str) -> None:
    assert Settings(_env_file=None, stripe_secret_key=key).stripe_secret_key == key


@pytest.mark.parametrize("key", [LIVE_KEY, "rk_live_" + "x" * 24, "not-a-key"])
def test_live_or_unknown_stripe_keys_are_rejected(key: str) -> None:
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, stripe_secret_key=key)

    # The error must explain the problem without leaking the key itself.
    assert "test-mode" in str(error.value)
    assert key not in str(error.value)
