"""Phase 7 financial models: fee plans, installments, immutable payments, allocations, adjustments, receipts."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    event,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.dependencies import Base
from app.models.student import BatchStudent, StudentProfile
from app.models.user import User


class FinancialSequence(Base):
    """Collision-safe sequential counter for payment, receipt, and adjustment numbers."""

    __tablename__ = "financial_sequences"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class FeePlan(Base):
    """Enrolment-specific fee agreement. Balances are NEVER stored here."""

    __tablename__ = "fee_plans"
    __table_args__ = (
        CheckConstraint("course_fee >= 0", name="ck_fee_plans_course_fee_nonneg"),
        CheckConstraint("admission_fee >= 0", name="ck_fee_plans_admission_fee_nonneg"),
        CheckConstraint(
            "discount_amount >= 0 AND discount_amount <= course_fee + admission_fee",
            name="ck_fee_plans_discount_valid",
        ),
        CheckConstraint(
            "plan_type IN ('full', 'installment')",
            name="ck_fee_plans_plan_type",
        ),
        CheckConstraint(
            "status IN ('active', 'settled', 'cancelled')",
            name="ck_fee_plans_status",
        ),
        Index("ix_fee_plans_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    enrolment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("batch_students.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    course_fee: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    admission_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    discount_reason: Mapped[str | None] = mapped_column(String(240))
    discount_approved_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    discount_approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    plan_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="full", server_default="full"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    enrolment: Mapped[BatchStudent] = relationship()
    discount_approved_by: Mapped[User | None] = relationship(
        foreign_keys=[discount_approved_by_id]
    )
    installments: Mapped[list["Installment"]] = relationship(
        back_populates="fee_plan",
        order_by="Installment.sequence",
        passive_deletes=True,
    )


class Installment(Base):
    """Scheduled installment belonging to an enrolment fee plan."""

    __tablename__ = "installments"
    __table_args__ = (
        UniqueConstraint("fee_plan_id", "sequence", name="uq_installments_plan_seq"),
        CheckConstraint("sequence > 0", name="ck_installments_sequence_pos"),
        CheckConstraint("amount > 0", name="ck_installments_amount_pos"),
        CheckConstraint(
            "status IN ('pending', 'partial', 'paid', 'waived')",
            name="ck_installments_status",
        ),
        Index("ix_installments_fee_plan_id", "fee_plan_id"),
        Index("ix_installments_due_date", "due_date"),
        Index("ix_installments_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    fee_plan_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fee_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str | None] = mapped_column(String(80))
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    fee_plan: Mapped[FeePlan] = relationship(back_populates="installments")
    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        back_populates="installment", passive_deletes=True
    )


class Payment(Base):
    """Immutable posted payment record. Corrections must use PaymentAdjustment."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount_pos"),
        CheckConstraint(
            "payment_method IN ('cash', 'upi', 'bank_transfer', 'card', 'other')",
            name="ck_payments_method",
        ),
        CheckConstraint("status IN ('posted')", name="ck_payments_status_posted"),
        Index("ix_payments_enrolment_id", "enrolment_id"),
        Index("ix_payments_student_id", "student_id"),
        Index("ix_payments_paid_at", "paid_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_number: Mapped[str] = mapped_column(
        String(40), nullable=False, unique=True, index=True
    )
    enrolment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("batch_students.id", ondelete="RESTRICT"),
        nullable=False,
    )
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("student_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(
        String(40), nullable=False, default="manual", server_default="manual"
    )
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="posted", server_default="posted"
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String(120), unique=True, index=True
    )
    request_fingerprint: Mapped[str | None] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    enrolment: Mapped[BatchStudent] = relationship()
    student: Mapped[StudentProfile] = relationship()
    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        back_populates="payment", passive_deletes=True
    )
    adjustments: Mapped[list["PaymentAdjustment"]] = relationship(
        back_populates="original_payment", passive_deletes=True
    )
    receipt: Mapped["Receipt | None"] = relationship(
        back_populates="payment", uselist=False, passive_deletes=True
    )


class PaymentAllocation(Base):
    """Immutable allocation of a payment amount to a specific installment."""

    __tablename__ = "payment_allocations"
    __table_args__ = (
        UniqueConstraint(
            "payment_id", "installment_id", name="uq_payment_allocations_unique"
        ),
        CheckConstraint("amount > 0", name="ck_payment_allocations_amount_pos"),
        Index("ix_payment_allocations_payment_id", "payment_id"),
        Index("ix_payment_allocations_installment_id", "installment_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    installment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("installments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    payment: Mapped[Payment] = relationship(back_populates="allocations")
    installment: Mapped[Installment] = relationship(back_populates="allocations")


class PaymentAdjustment(Base):
    """Immutable reversal, refund, or adjustment entry linked to a posted payment."""

    __tablename__ = "payment_adjustments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_adjustments_amount_pos"),
        CheckConstraint(
            "adjustment_type IN ('reversal', 'refund', 'adjustment')",
            name="ck_payment_adjustments_type",
        ),
        Index("ix_payment_adjustments_payment_id", "original_payment_id"),
        Index("ix_payment_adjustments_occurred_at", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    adjustment_number: Mapped[str] = mapped_column(
        String(40), nullable=False, unique=True, index=True
    )
    original_payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    adjustment_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str | None] = mapped_column(
        String(120), unique=True, index=True
    )
    created_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    original_payment: Mapped[Payment] = relationship(back_populates="adjustments")
    allocations: Mapped[list["PaymentAdjustmentAllocation"]] = relationship(
        back_populates="adjustment", passive_deletes=True
    )


class PaymentAdjustmentAllocation(Base):
    """Immutable installment-level breakdown for reversals and refunds."""

    __tablename__ = "payment_adjustment_allocations"
    __table_args__ = (
        UniqueConstraint(
            "adjustment_id",
            "installment_id",
            name="uq_payment_adjustment_allocations_unique",
        ),
        CheckConstraint(
            "amount > 0", name="ck_payment_adjustment_allocations_amount_pos"
        ),
        Index("ix_payment_adj_alloc_adjustment_id", "adjustment_id"),
        Index("ix_payment_adj_alloc_installment_id", "installment_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    adjustment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payment_adjustments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    installment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("installments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    adjustment: Mapped[PaymentAdjustment] = relationship(back_populates="allocations")
    installment: Mapped[Installment] = relationship()


class Receipt(Base):
    """Immutable receipt metadata referencing a generated PDF on disk."""

    __tablename__ = "receipts"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    receipt_number: Mapped[str] = mapped_column(
        String(40), nullable=False, unique=True, index=True
    )
    payment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    balance_after_payment: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR", server_default="INR"
    )
    pdf_storage_path: Mapped[str | None] = mapped_column(String(512))
    issued_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    payment: Mapped[Payment] = relationship(back_populates="receipt")


def _forbid_mutation(mapper, connection, target) -> None:  # type: ignore[no-untyped-def]
    raise ValueError(
        f"{target.__class__.__name__} is an immutable financial record and cannot be modified or deleted."
    )


for _immutable_cls in (
    Payment,
    PaymentAllocation,
    PaymentAdjustment,
    PaymentAdjustmentAllocation,
    Receipt,
):
    event.listen(_immutable_cls, "before_update", _forbid_mutation)
    event.listen(_immutable_cls, "before_delete", _forbid_mutation)
