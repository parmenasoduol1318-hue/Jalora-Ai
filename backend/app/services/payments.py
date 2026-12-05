"""Payments adapter (A§ payments & travel).

Mock mode is deterministic and never moves money. Live Stripe transfers are
unavailable until Jalora can resolve and verify a recipient destination and
confirm the provider's final transfer status.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import SessionLocal
from app.models.integration import Integration

_AMOUNT_SCALE = 100  # major currency units -> minor units (cents)


class PaymentError(Exception):
    """Structured failure for payment operations (never carries secrets)."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass
class PaymentReceipt:
    provider: str  # "stripe" | "mock"
    to: str  # recipient (phone / email / name / account id)
    amount: int  # minor units (cents)
    currency: str  # e.g. "usd"
    receipt_id: str  # deterministic for the mock
    status: str  # "simulated" | provider-reported status
    description: str = ""

    def as_dict(self) -> dict:
        return {
            "provider": self.provider,
            "to": self.to,
            "amount": self.amount,
            "currency": self.currency,
            "receipt_id": self.receipt_id,
            "status": self.status,
            "description": self.description,
            "mock": self.provider == "mock",
        }


def _norm_currency(currency: str) -> str:
    return ((currency or "usd").strip().lower()[:3] or "usd")


def _to_cents(amount) -> int:
    try:
        value = Decimal(str(amount))
        if not value.is_finite():
            raise ValueError("Amount must be finite.")
        return int(
            (value * _AMOUNT_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Amount must be a finite number.") from exc


def _fingerprint(*parts) -> str:
    raw = ":".join(str(p) for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def get_integration(db: Session, *, user_id: str, provider: str) -> Integration | None:
    return db.scalar(
        select(Integration).where(
            Integration.user_id == user_id, Integration.provider == provider
        )
    )


def resolve_provider(db: Session, *, user_id: str) -> str:
    """Return ``"stripe"`` only when the deployment is Stripe-configured *and* the
    user has a connected ``stripe`` integration; otherwise ``"mock"``."""
    settings = get_settings()
    if not (settings.stripe_client_id and settings.stripe_client_secret):
        return "mock"
    forced = (settings.payments_provider or "auto").strip().lower()
    if forced == "mock":
        return "mock"
    row = db.scalar(
        select(Integration).where(
            Integration.user_id == user_id,
            Integration.provider == "stripe",
            Integration.status == "connected",
        )
    )
    return "stripe" if row is not None else "mock"


class _MockPayments:
    """Deterministic offline payments provider (no network)."""

    _SALT = "jalora-mock-payments-v1"

    def send_payment(self, recipient: str, amount_cents: int, currency: str,
                     description: str) -> PaymentReceipt:
        rid = "pymt_" + _fingerprint(
            self._SALT, recipient, amount_cents, currency, description)
        return PaymentReceipt(
            provider="mock", to=recipient, amount=amount_cents, currency=currency,
            receipt_id=rid, status="simulated", description=description,
        )


_MOCK = _MockPayments()


async def send_payment(*, user_id: str, recipient: str, amount,
                       currency: str = "usd", description: str = "") -> PaymentReceipt:
    """Simulate offline requests; reject live payments without verified payees."""
    if not recipient or not str(recipient).strip():
        raise PaymentError("INVALID_RECIPIENT", "A recipient is required.")
    try:
        amount_cents = _to_cents(amount)
    except (TypeError, ValueError) as exc:
        raise PaymentError("INVALID_AMOUNT", "Amount must be a positive number.") from exc
    if amount_cents <= 0:
        raise PaymentError("INVALID_AMOUNT", "Amount must be greater than zero.")
    currency = _norm_currency(currency)

    db = SessionLocal()
    try:
        provider = resolve_provider(db, user_id=user_id)
        if provider == "stripe":
            raise PaymentError(
                "RECIPIENT_DESTINATION_UNSUPPORTED",
                "Live payments are unavailable: Jalora cannot yet verify a "
                "recipient payment destination. No payment was attempted.",
            )
        else:
            receipt = _MOCK.send_payment(recipient, amount_cents, currency, description)
        return receipt
    finally:
        db.close()
