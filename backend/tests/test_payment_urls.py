from airport.config import Settings


def test_stripe_returns_the_customer_to_the_frontend() -> None:
    settings = Settings(_env_file=None)

    # Stripe fills the placeholder in; without it the success page would not know the session.
    assert "{CHECKOUT_SESSION_ID}" in settings.payment_success_url
    assert settings.payment_success_url.startswith(settings.cors_origin_list[0])
    assert settings.payment_cancel_url.startswith(settings.cors_origin_list[0])
