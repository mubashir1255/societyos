from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


class IntegrationUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Checkout:
    reference: str
    amount: Decimal
    currency: str = "PKR"


class PaymentProvider(Protocol):
    def create_checkout(self, checkout: Checkout) -> str: ...
    def verify_webhook(self, body: bytes, signature: str) -> dict: ...


class DisabledProvider:
    def create_checkout(self, checkout):
        raise IntegrationUnavailable("No verified payment provider is configured.")

    def verify_webhook(self, body, signature):
        raise IntegrationUnavailable("Webhook processing is disabled.")


def payment_provider():
    """Environment-controlled adapter boundary; never activate an unconfigured gateway."""
    import os
    from django.core.exceptions import ImproperlyConfigured
    from django.utils.module_loading import import_string

    selected = os.getenv("PAYMENT_GATEWAY", "").strip().lower()
    names = {"jazzcash", "easypaisa", "payfast", "bank", "stripe"}
    if not selected or os.getenv("PAYMENT_INTEGRATIONS_ENABLED", "0") != "1":
        return DisabledProvider()
    if selected not in names:
        raise ImproperlyConfigured("Unknown PAYMENT_GATEWAY")
    adapter = os.getenv("PAYMENT_PROVIDER_CLASS", "")
    if not adapter:
        raise ImproperlyConfigured(
            "Enabled gateways require a sandbox-verified PAYMENT_PROVIDER_CLASS"
        )
    provider = import_string(adapter)()
    if not all(
        callable(getattr(provider, name, None))
        for name in ["create_checkout", "verify_webhook"]
    ):
        raise ImproperlyConfigured(
            "Payment adapter does not implement the provider contract"
        )
    return provider


# Future providers: JazzCash, Easypaisa, PayFast, bank gateways and Stripe.
# All must verify signatures, match invoice currency/amount and enforce unique transaction references.
