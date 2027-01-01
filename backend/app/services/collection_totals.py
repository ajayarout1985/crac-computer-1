"""Shared gross, adjustment, and net collection totals for a UTC date range."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.finance import Payment, PaymentAdjustment
from app.schemas.finance import quantize_money


def collection_totals(
    db: Session, start: datetime, end: datetime
) -> tuple[Decimal, Decimal, Decimal]:
    gross_raw = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.paid_at >= start,
            Payment.paid_at < end,
        )
    )
    adjustment_raw = db.scalar(
        select(func.coalesce(func.sum(PaymentAdjustment.amount), 0)).where(
            PaymentAdjustment.occurred_at >= start,
            PaymentAdjustment.occurred_at < end,
        )
    )
    gross = quantize_money(Decimal(str(gross_raw or 0)))
    adjustments = quantize_money(Decimal(str(adjustment_raw or 0)))
    return gross, adjustments, quantize_money(gross - adjustments)
