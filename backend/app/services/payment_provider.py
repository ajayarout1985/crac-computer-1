"""Payment-provider abstraction for manual offline payments and future gateways."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class PaymentAuthorizationResult:
    provider_name: str
    accepted: bool
    provider_reference: str | None = None


class PaymentProvider(Protocol):
    name: str

    def record(
        self,
        *,
        amount: Decimal,
        currency: str,
        payment_method: str,
        reference_number: str | None,
    ) -> PaymentAuthorizationResult: ...


class ManualPaymentProvider:
    """Default offline/desk provider (cash, UPI, bank transfer, POS card ref)."""

    name = "manual"

    def record(
        self,
        *,
        amount: Decimal,
        currency: str,
        payment_method: str,
        reference_number: str | None,
    ) -> PaymentAuthorizationResult:
        if amount <= Decimal("0.00"):
            raise ValueError("Payment amount must be positive.")
        return PaymentAuthorizationResult(
            provider_name=self.name,
            accepted=True,
            provider_reference=reference_number,
        )


def get_payment_provider() -> PaymentProvider:
    return ManualPaymentProvider()
