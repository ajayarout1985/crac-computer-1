"""Pydantic v2 schemas for Phase 10 financial reports and CSV/PDF exports."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

PaymentMethod = Literal["cash", "upi", "bank_transfer", "card", "other"]
AdjustmentType = Literal["reversal", "refund", "adjustment"]
ExportFormat = Literal["csv", "pdf"]
ReportKind = Literal[
    "collections",
    "payment-methods",
    "courses",
    "outstanding",
    "adjustments",
    "discounts",
    "student-ledger",
]


class ReconciliationTotals(BaseModel):
    date_from: date
    date_to: date
    currency: str
    gross_collections: Decimal
    total_adjustments: Decimal
    net_collections: Decimal
    payment_count: int
    adjustment_count: int
    ledger_gross_sum: Decimal
    ledger_adjustment_sum: Decimal
    ledger_net_sum: Decimal
    is_reconciled: bool


class DailyCollectionRow(BaseModel):
    date: date
    payment_count: int
    gross_amount: Decimal
    adjustment_count: int
    adjustment_amount: Decimal
    net_amount: Decimal


class DailyCollectionsReport(BaseModel):
    totals: ReconciliationTotals
    rows: list[DailyCollectionRow]


class PaymentMethodSummaryRow(BaseModel):
    payment_method: PaymentMethod
    payment_count: int
    gross_amount: Decimal
    adjustment_amount: Decimal
    net_amount: Decimal


class PaymentMethodSummaryReport(BaseModel):
    totals: ReconciliationTotals
    rows: list[PaymentMethodSummaryRow]


class CourseCollectionRow(BaseModel):
    course_id: UUID
    course_code: str
    course_title: str
    payment_count: int
    gross_amount: Decimal
    adjustment_amount: Decimal
    net_amount: Decimal


class CourseCollectionsReport(BaseModel):
    totals: ReconciliationTotals
    rows: list[CourseCollectionRow]


class StudentLedgerEntry(BaseModel):
    occurred_at: datetime
    entry_type: Literal["payment", "reversal", "refund", "adjustment"]
    reference_number: str
    receipt_number: str | None = None
    course_title: str
    batch_code: str
    payment_method: str | None = None
    debit_adjustment: Decimal
    credit_payment: Decimal
    running_net_collected: Decimal
    note: str | None = None


class StudentLedgerReport(BaseModel):
    student_id: UUID
    admission_number: str
    full_name: str
    currency: str
    total_gross_fee: Decimal
    total_discount: Decimal
    total_net_payable: Decimal
    total_payments: Decimal
    total_adjustments: Decimal
    net_collected: Decimal
    outstanding_balance: Decimal
    entries: list[StudentLedgerEntry]


class OutstandingInstallmentRow(BaseModel):
    fee_plan_id: UUID
    enrolment_id: UUID
    student_id: UUID
    admission_number: str
    student_name: str
    course_title: str
    batch_code: str
    installment_sequence: int
    installment_label: str | None = None
    due_date: date
    installment_amount: Decimal
    net_paid_amount: Decimal
    remaining_amount: Decimal
    is_overdue: bool
    days_overdue: int


class OutstandingReport(BaseModel):
    as_of_date: date
    currency: str
    overdue_only: bool
    total_outstanding_amount: Decimal
    total_overdue_amount: Decimal
    installment_count: int
    overdue_count: int
    rows: list[OutstandingInstallmentRow]


class AdjustmentReportRow(BaseModel):
    adjustment_id: UUID
    adjustment_number: str
    adjustment_type: AdjustmentType
    occurred_at: datetime
    original_payment_number: str
    payment_method: PaymentMethod
    admission_number: str
    student_name: str
    course_title: str
    batch_code: str
    amount: Decimal
    reason: str


class AdjustmentsReport(BaseModel):
    date_from: date
    date_to: date
    currency: str
    total_amount: Decimal
    count: int
    rows: list[AdjustmentReportRow]


class DiscountReportRow(BaseModel):
    fee_plan_id: UUID
    admission_number: str
    student_name: str
    course_title: str
    batch_code: str
    gross_fee: Decimal
    discount_amount: Decimal
    net_payable: Decimal
    discount_reason: str | None = None
    approved_at: datetime | None = None


class DiscountsReport(BaseModel):
    date_from: date
    date_to: date
    currency: str
    total_discount_amount: Decimal
    count: int
    rows: list[DiscountReportRow]
