"""Pydantic v2 schemas for Phase 7 fees, installments, payments, receipts, and reports."""

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PaymentMethod = Literal["cash", "upi", "bank_transfer", "card", "other"]
PlanType = Literal["full", "installment"]
FeePlanStatus = Literal["active", "settled", "cancelled"]
InstallmentStatus = Literal["pending", "partial", "paid", "waived"]
AdjustmentType = Literal["reversal", "refund", "adjustment"]

_TWO_DP = Decimal("0.01")
_CARD_LIKE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def _strip_optional(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


def _reject_card_number(value: str | None) -> str | None:
    if value is not None and _CARD_LIKE_RE.search(value):
        raise ValueError(
            "Do not store card numbers in reference fields. Enter only a non-sensitive transaction/UTR reference."
        )
    return value


# ---- Fee Plans & Installments ----


class InstallmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sequence: int | None = Field(default=None, ge=1)
    label: str | None = Field(default=None, max_length=80)
    due_date: date
    amount: Decimal = Field(gt=0)

    @field_validator("label", mode="before")
    @classmethod
    def strip_label(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("amount")
    @classmethod
    def round_amount(cls, value: Decimal) -> Decimal:
        return quantize_money(value)


class FeePlanCreate(BaseModel):
    """Create an enrolment-specific fee plan. Never accepts browser-supplied balances."""

    model_config = ConfigDict(extra="forbid")

    enrolment_id: UUID
    course_fee: Decimal = Field(ge=0)
    admission_fee: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_reason: str | None = Field(default=None, max_length=240)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    plan_type: PlanType = "full"
    # Optional custom schedule OR auto-generated evenly across `installment_count`
    installments: list[InstallmentInput] | None = None
    installment_count: int | None = Field(default=None, ge=1, le=36)
    first_due_date: date | None = None
    interval_days: int = Field(default=30, ge=7, le=180)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("currency", mode="before")
    @classmethod
    def norm_currency(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("discount_reason", "notes", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("course_fee", "admission_fee", "discount_amount")
    @classmethod
    def round_money(cls, value: Decimal) -> Decimal:
        return quantize_money(value)

    @model_validator(mode="after")
    def validate_plan(self) -> "FeePlanCreate":
        gross = self.course_fee + self.admission_fee
        if self.discount_amount > gross:
            raise ValueError("discount_amount cannot exceed course_fee + admission_fee.")
        if self.discount_amount > Decimal("0.00") and not self.discount_reason:
            raise ValueError(
                "discount_reason is required when applying a discount or scholarship."
            )
        if self.plan_type == "installment":
            if not self.installments and not self.installment_count:
                raise ValueError(
                    "Provide either an explicit installments schedule or installment_count."
                )
        return self


class InstallmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    fee_plan_id: UUID
    sequence: int
    label: str | None = None
    due_date: date
    amount: Decimal
    allocated_amount: Decimal = Decimal("0.00")
    reversed_amount: Decimal = Decimal("0.00")
    net_paid_amount: Decimal = Decimal("0.00")
    remaining_amount: Decimal = Decimal("0.00")
    status: InstallmentStatus
    is_overdue: bool = False


class FeePlanRead(BaseModel):
    id: UUID
    enrolment_id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    batch_code: str
    batch_name: str
    course_title: str
    course_fee: Decimal
    admission_fee: Decimal
    gross_fee: Decimal
    discount_amount: Decimal
    discount_reason: str | None = None
    discount_approved_by_id: UUID | None = None
    discount_approved_at: datetime | None = None
    net_payable: Decimal
    total_paid: Decimal
    total_adjusted: Decimal
    net_collected: Decimal
    outstanding_balance: Decimal
    currency: str
    plan_type: PlanType
    status: FeePlanStatus
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
    installments: list[InstallmentRead] = Field(default_factory=list)


# ---- Payments & Allocations ----


class PaymentAllocationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    installment_id: UUID
    amount: Decimal = Field(gt=0)

    @field_validator("amount")
    @classmethod
    def round_amount(cls, value: Decimal) -> Decimal:
        return quantize_money(value)


class PaymentCreate(BaseModel):
    """Post an immutable payment allocated to one or more installments."""

    model_config = ConfigDict(extra="forbid")

    enrolment_id: UUID
    amount: Decimal = Field(gt=0)
    payment_method: PaymentMethod
    reference_number: str | None = Field(default=None, max_length=120)
    paid_at: datetime | None = None
    allocations: list[PaymentAllocationInput] = Field(min_length=1)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("reference_number", "idempotency_key", "notes", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("reference_number")
    @classmethod
    def check_no_card_number(cls, value: str | None) -> str | None:
        return _reject_card_number(value)

    @field_validator("amount")
    @classmethod
    def round_amount(cls, value: Decimal) -> Decimal:
        return quantize_money(value)

    @model_validator(mode="after")
    def validate_allocations(self) -> "PaymentCreate":
        seen: set[UUID] = set()
        total = Decimal("0.00")
        for alloc in self.allocations:
            if alloc.installment_id in seen:
                raise ValueError("Duplicate installment_id in payment allocations.")
            seen.add(alloc.installment_id)
            total += alloc.amount
        if quantize_money(total) != self.amount:
            raise ValueError(
                f"Sum of allocations ({quantize_money(total)}) must equal payment amount ({self.amount})."
            )
        return self


class PaymentAllocationRead(BaseModel):
    id: UUID
    installment_id: UUID
    installment_sequence: int
    installment_label: str | None = None
    amount: Decimal


class AdjustmentAllocationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    installment_id: UUID
    amount: Decimal = Field(gt=0)

    @field_validator("amount")
    @classmethod
    def round_amount(cls, value: Decimal) -> Decimal:
        return quantize_money(value)


class PaymentAdjustmentCreate(BaseModel):
    """Reverse/refund all or part of a posted payment with mandatory reason."""

    model_config = ConfigDict(extra="forbid")

    adjustment_type: AdjustmentType = "refund"
    amount: Decimal = Field(gt=0)
    reason: str = Field(min_length=5, max_length=500)
    reference_number: str | None = Field(default=None, max_length=120)
    allocations: list[AdjustmentAllocationInput] = Field(min_length=1)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)

    @field_validator("reason", mode="before")
    @classmethod
    def strip_req(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("reference_number", "idempotency_key", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("reference_number")
    @classmethod
    def check_no_card_number(cls, value: str | None) -> str | None:
        return _reject_card_number(value)

    @field_validator("amount")
    @classmethod
    def round_amount(cls, value: Decimal) -> Decimal:
        return quantize_money(value)

    @model_validator(mode="after")
    def validate_allocations(self) -> "PaymentAdjustmentCreate":
        seen: set[UUID] = set()
        total = Decimal("0.00")
        for alloc in self.allocations:
            if alloc.installment_id in seen:
                raise ValueError("Duplicate installment_id in adjustment allocations.")
            seen.add(alloc.installment_id)
            total += alloc.amount
        if quantize_money(total) != self.amount:
            raise ValueError(
                f"Sum of adjustment allocations ({quantize_money(total)}) must equal adjustment amount ({self.amount})."
            )
        return self


class PaymentAdjustmentRead(BaseModel):
    id: UUID
    adjustment_number: str
    original_payment_id: UUID
    adjustment_type: AdjustmentType
    amount: Decimal
    currency: str
    reason: str
    reference_number: str | None = None
    occurred_at: datetime
    allocations: list[AdjustmentAllocationInput] = Field(default_factory=list)


class ReceiptRead(BaseModel):
    id: UUID
    receipt_number: str
    payment_id: UUID
    payment_number: str
    student_name: str
    admission_number: str
    course_title: str
    batch_code: str
    amount: Decimal
    payment_method: PaymentMethod
    reference_number: str | None = None
    balance_after_payment: Decimal
    currency: str
    issued_at: datetime
    has_pdf: bool


class PaymentRead(BaseModel):
    id: UUID
    payment_number: str
    enrolment_id: UUID
    student_id: UUID
    student_name: str
    admission_number: str
    batch_code: str
    course_title: str
    amount: Decimal
    adjusted_amount: Decimal
    net_amount: Decimal
    currency: str
    payment_method: PaymentMethod
    reference_number: str | None = None
    provider: str
    paid_at: datetime
    status: Literal["posted"]
    notes: str | None = None
    allocations: list[PaymentAllocationRead] = Field(default_factory=list)
    adjustments: list[PaymentAdjustmentRead] = Field(default_factory=list)
    receipt: ReceiptRead | None = None
    idempotent_replay: bool = False


# ---- Student Portal & Reconciliation / Reports ----


class StudentFeeSummary(BaseModel):
    student_id: UUID
    admission_number: str
    full_name: str
    currency: str
    total_gross_fee: Decimal
    total_discount: Decimal
    total_net_payable: Decimal
    total_paid: Decimal
    total_adjusted: Decimal
    total_net_collected: Decimal
    total_outstanding: Decimal
    fee_plans: list[FeePlanRead] = Field(default_factory=list)
    payments: list[PaymentRead] = Field(default_factory=list)


class PaymentMethodTotal(BaseModel):
    payment_method: PaymentMethod
    count: int
    total_amount: Decimal


class FinanceReportSummary(BaseModel):
    date_from: date
    date_to: date
    currency: str
    gross_collections: Decimal
    total_adjustments: Decimal
    net_collections: Decimal
    payment_count: int
    adjustment_count: int
    total_outstanding_all_plans: Decimal
    total_overdue_installments_amount: Decimal
    overdue_installment_count: int
    by_method: list[PaymentMethodTotal] = Field(default_factory=list)
