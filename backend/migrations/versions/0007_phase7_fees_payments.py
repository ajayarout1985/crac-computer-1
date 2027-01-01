"""Add Phase 7 fee plans, installments, immutable payments, allocations, adjustments, receipts.

Revision ID: 0007_phase7_fees_payments
Revises: 0006_phase6_academics
Create Date: 2026-12-29 19:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_phase7_fees_payments"
down_revision: str | Sequence[str] | None = "0006_phase6_academics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "financial_sequences",
        sa.Column("key", sa.String(length=32), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "fee_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("enrolment_id", sa.Uuid(), nullable=False),
        sa.Column("course_fee", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "admission_fee",
            sa.Numeric(precision=12, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column(
            "discount_amount",
            sa.Numeric(precision=12, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("discount_reason", sa.String(length=240), nullable=True),
        sa.Column("discount_approved_by_id", sa.Uuid(), nullable=True),
        sa.Column("discount_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("plan_type", sa.String(length=16), server_default="full", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("course_fee >= 0", name="ck_fee_plans_course_fee_nonneg"),
        sa.CheckConstraint("admission_fee >= 0", name="ck_fee_plans_admission_fee_nonneg"),
        sa.CheckConstraint(
            "discount_amount >= 0 AND discount_amount <= course_fee + admission_fee",
            name="ck_fee_plans_discount_valid",
        ),
        sa.CheckConstraint(
            "plan_type IN ('full', 'installment')", name="ck_fee_plans_plan_type"
        ),
        sa.CheckConstraint(
            "status IN ('active', 'settled', 'cancelled')", name="ck_fee_plans_status"
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["discount_approved_by_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["enrolment_id"], ["batch_students.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fee_plans_enrolment_id", "fee_plans", ["enrolment_id"], unique=True)
    op.create_index("ix_fee_plans_status", "fee_plans", ["status"])

    op.create_table(
        "installments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("fee_plan_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("sequence > 0", name="ck_installments_sequence_pos"),
        sa.CheckConstraint("amount > 0", name="ck_installments_amount_pos"),
        sa.CheckConstraint(
            "status IN ('pending', 'partial', 'paid', 'waived')",
            name="ck_installments_status",
        ),
        sa.ForeignKeyConstraint(["fee_plan_id"], ["fee_plans.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fee_plan_id", "sequence", name="uq_installments_plan_seq"),
    )
    op.create_index("ix_installments_due_date", "installments", ["due_date"])
    op.create_index("ix_installments_fee_plan_id", "installments", ["fee_plan_id"])
    op.create_index("ix_installments_status", "installments", ["status"])

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_number", sa.String(length=40), nullable=False),
        sa.Column("enrolment_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("payment_method", sa.String(length=20), nullable=False),
        sa.Column("reference_number", sa.String(length=120), nullable=True),
        sa.Column("provider", sa.String(length=40), server_default="manual", nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="posted", nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount_pos"),
        sa.CheckConstraint(
            "payment_method IN ('cash', 'upi', 'bank_transfer', 'card', 'other')",
            name="ck_payments_method",
        ),
        sa.CheckConstraint("status IN ('posted')", name="ck_payments_status_posted"),
        sa.ForeignKeyConstraint(
            ["enrolment_id"], ["batch_students.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["recorded_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["student_id"], ["student_profiles.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_payments_enrolment_id", "payments", ["enrolment_id"])
    op.create_index("ix_payments_idempotency_key", "payments", ["idempotency_key"], unique=True)
    op.create_index("ix_payments_paid_at", "payments", ["paid_at"])
    op.create_index("ix_payments_payment_number", "payments", ["payment_number"], unique=True)
    op.create_index("ix_payments_student_id", "payments", ["student_id"])

    op.create_table(
        "payment_allocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("installment_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name="ck_payment_allocations_amount_pos"),
        sa.ForeignKeyConstraint(
            ["installment_id"], ["installments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "payment_id", "installment_id", name="uq_payment_allocations_unique"
        ),
    )
    op.create_index(
        "ix_payment_allocations_installment_id",
        "payment_allocations",
        ["installment_id"],
    )
    op.create_index(
        "ix_payment_allocations_payment_id", "payment_allocations", ["payment_id"]
    )

    op.create_table(
        "payment_adjustments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("adjustment_number", sa.String(length=40), nullable=False),
        sa.Column("original_payment_id", sa.Uuid(), nullable=False),
        sa.Column("adjustment_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("reference_number", sa.String(length=120), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name="ck_payment_adjustments_amount_pos"),
        sa.CheckConstraint(
            "adjustment_type IN ('reversal', 'refund', 'adjustment')",
            name="ck_payment_adjustments_type",
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["original_payment_id"], ["payments.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_payment_adjustments_adjustment_number",
        "payment_adjustments",
        ["adjustment_number"],
        unique=True,
    )
    op.create_index(
        "ix_payment_adjustments_idempotency_key",
        "payment_adjustments",
        ["idempotency_key"],
        unique=True,
    )
    op.create_index(
        "ix_payment_adjustments_occurred_at", "payment_adjustments", ["occurred_at"]
    )
    op.create_index(
        "ix_payment_adjustments_payment_id",
        "payment_adjustments",
        ["original_payment_id"],
    )

    op.create_table(
        "payment_adjustment_allocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("adjustment_id", sa.Uuid(), nullable=False),
        sa.Column("installment_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "amount > 0", name="ck_payment_adjustment_allocations_amount_pos"
        ),
        sa.ForeignKeyConstraint(
            ["adjustment_id"], ["payment_adjustments.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["installment_id"], ["installments.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "adjustment_id",
            "installment_id",
            name="uq_payment_adjustment_allocations_unique",
        ),
    )
    op.create_index(
        "ix_payment_adj_alloc_adjustment_id",
        "payment_adjustment_allocations",
        ["adjustment_id"],
    )
    op.create_index(
        "ix_payment_adj_alloc_installment_id",
        "payment_adjustment_allocations",
        ["installment_id"],
    )

    op.create_table(
        "receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("receipt_number", sa.String(length=40), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "balance_after_payment", sa.Numeric(precision=12, scale=2), nullable=False
        ),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("pdf_storage_path", sa.String(length=512), nullable=True),
        sa.Column("issued_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["issued_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_receipts_payment_id", "receipts", ["payment_id"], unique=True)
    op.create_index(
        "ix_receipts_receipt_number", "receipts", ["receipt_number"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_receipts_receipt_number", table_name="receipts")
    op.drop_index("ix_receipts_payment_id", table_name="receipts")
    op.drop_table("receipts")
    op.drop_index(
        "ix_payment_adj_alloc_installment_id",
        table_name="payment_adjustment_allocations",
    )
    op.drop_index(
        "ix_payment_adj_alloc_adjustment_id",
        table_name="payment_adjustment_allocations",
    )
    op.drop_table("payment_adjustment_allocations")
    op.drop_index("ix_payment_adjustments_payment_id", table_name="payment_adjustments")
    op.drop_index("ix_payment_adjustments_occurred_at", table_name="payment_adjustments")
    op.drop_index(
        "ix_payment_adjustments_idempotency_key", table_name="payment_adjustments"
    )
    op.drop_index(
        "ix_payment_adjustments_adjustment_number", table_name="payment_adjustments"
    )
    op.drop_table("payment_adjustments")
    op.drop_index("ix_payment_allocations_payment_id", table_name="payment_allocations")
    op.drop_index(
        "ix_payment_allocations_installment_id", table_name="payment_allocations"
    )
    op.drop_table("payment_allocations")
    op.drop_index("ix_payments_student_id", table_name="payments")
    op.drop_index("ix_payments_payment_number", table_name="payments")
    op.drop_index("ix_payments_paid_at", table_name="payments")
    op.drop_index("ix_payments_idempotency_key", table_name="payments")
    op.drop_index("ix_payments_enrolment_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_installments_status", table_name="installments")
    op.drop_index("ix_installments_fee_plan_id", table_name="installments")
    op.drop_index("ix_installments_due_date", table_name="installments")
    op.drop_table("installments")
    op.drop_index("ix_fee_plans_status", table_name="fee_plans")
    op.drop_index("ix_fee_plans_enrolment_id", table_name="fee_plans")
    op.drop_table("fee_plans")
    op.drop_table("financial_sequences")
