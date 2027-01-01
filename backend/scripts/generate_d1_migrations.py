"""Generate the Cloudflare D1 schema from the SQLAlchemy model metadata."""

from __future__ import annotations

from pathlib import Path
import sys

from sqlalchemy import CheckConstraint, Integer, MetaData, text
from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateIndex, CreateTable, DefaultClause

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

import app.models  # noqa: F401
from app.core.dependencies import Base

MIGRATION_DIR = BACKEND_ROOT / "migrations" / "versions" / "d1"

MIGRATION_TABLES = {
    "0001_initial_schema.sql": (
        "users",
        "refresh_sessions",
        "institute_settings",
        "audit_logs",
        "public_rate_limits",
    ),
    "0002_academic_modules.sql": (
        "courses",
        "course_modules",
        "enquiries",
        "student_profiles",
        "teacher_profiles",
        "staff_profiles",
        "batches",
        "batch_students",
    ),
    "0003_finance_modules.sql": (
        "financial_sequences",
        "fee_plans",
        "installments",
        "payments",
        "payment_allocations",
        "payment_adjustments",
        "payment_adjustment_allocations",
        "receipts",
    ),
    "0004_attendance_certificates.sql": (
        "attendance_sessions",
        "attendance_records",
        "assessments",
        "assessment_results",
        "certificate_templates",
        "certificates",
    ),
}

MONEY_COLUMNS = {
    "courses": {"fee_amount"},
    "batch_students": {"agreed_fee", "discount_amount"},
    "fee_plans": {"course_fee", "admission_fee", "discount_amount"},
    "installments": {"amount"},
    "payments": {"amount"},
    "payment_allocations": {"amount"},
    "payment_adjustments": {"amount"},
    "payment_adjustment_allocations": {"amount"},
    "receipts": {"balance_after_payment"},
}

FINANCE_TRIGGERS = """
CREATE TRIGGER d1_payments_no_update
BEFORE UPDATE ON payments
BEGIN
    SELECT RAISE(ABORT, 'posted payments are immutable');
END;

CREATE TRIGGER d1_payments_no_delete
BEFORE DELETE ON payments
BEGIN
    SELECT RAISE(ABORT, 'posted payments cannot be deleted');
END;

CREATE TRIGGER d1_payment_allocations_validate
BEFORE INSERT ON payment_allocations
BEGIN
    SELECT CASE
        WHEN NEW.amount <= 0
        THEN RAISE(ABORT, 'allocation amount must be positive')
        WHEN COALESCE((
            SELECT SUM(amount) FROM payment_allocations
            WHERE payment_id = NEW.payment_id
        ), 0) + NEW.amount > (
            SELECT amount FROM payments WHERE id = NEW.payment_id
        )
        THEN RAISE(ABORT, 'payment over-allocation')
        WHEN (
            SELECT bs.id
            FROM installments i
            JOIN fee_plans fp ON fp.id = i.fee_plan_id
            JOIN batch_students bs ON bs.id = fp.enrolment_id
            WHERE i.id = NEW.installment_id
        ) IS NOT (
            SELECT enrolment_id FROM payments WHERE id = NEW.payment_id
        )
        THEN RAISE(ABORT, 'payment and installment enrolments do not match')
        WHEN COALESCE((
            SELECT SUM(amount) FROM payment_allocations
            WHERE installment_id = NEW.installment_id
        ), 0) - COALESCE((
            SELECT SUM(aa.amount)
            FROM payment_adjustment_allocations aa
            JOIN payment_adjustments pa ON pa.id = aa.adjustment_id
            WHERE aa.installment_id = NEW.installment_id
        ), 0) + NEW.amount > (
            SELECT amount FROM installments WHERE id = NEW.installment_id
        )
        THEN RAISE(ABORT, 'installment over-allocation')
    END;
END;

CREATE TRIGGER d1_payment_allocations_no_update
BEFORE UPDATE ON payment_allocations
BEGIN
    SELECT RAISE(ABORT, 'payment allocations are immutable');
END;

CREATE TRIGGER d1_payment_allocations_no_delete
BEFORE DELETE ON payment_allocations
BEGIN
    SELECT RAISE(ABORT, 'payment allocations cannot be deleted');
END;

CREATE TRIGGER d1_payment_adjustments_no_update
BEFORE UPDATE ON payment_adjustments
BEGIN
    SELECT RAISE(ABORT, 'payment adjustments are immutable');
END;

CREATE TRIGGER d1_payment_adjustments_no_delete
BEFORE DELETE ON payment_adjustments
BEGIN
    SELECT RAISE(ABORT, 'payment adjustments cannot be deleted');
END;

CREATE TRIGGER d1_payment_adjustments_validate
BEFORE INSERT ON payment_adjustments
BEGIN
    SELECT CASE
        WHEN NEW.amount <= 0
        THEN RAISE(ABORT, 'adjustment amount must be positive')
        WHEN COALESCE((
            SELECT SUM(amount) FROM payment_adjustments
            WHERE original_payment_id = NEW.original_payment_id
        ), 0) + NEW.amount > (
            SELECT amount FROM payments WHERE id = NEW.original_payment_id
        )
        THEN RAISE(ABORT, 'adjustment exceeds posted payment amount')
    END;
END;

CREATE TRIGGER d1_payment_adjustment_allocations_validate
BEFORE INSERT ON payment_adjustment_allocations
BEGIN
    SELECT CASE
        WHEN NEW.amount <= 0
        THEN RAISE(ABORT, 'adjustment allocation must be positive')
        WHEN COALESCE((
            SELECT SUM(amount) FROM payment_adjustment_allocations
            WHERE adjustment_id = NEW.adjustment_id
        ), 0) + NEW.amount > (
            SELECT amount FROM payment_adjustments WHERE id = NEW.adjustment_id
        )
        THEN RAISE(ABORT, 'adjustment over-allocation')
        WHEN NEW.amount > COALESCE((
            SELECT SUM(pa.amount)
            FROM payment_allocations pa
            WHERE pa.payment_id = (
                SELECT original_payment_id
                FROM payment_adjustments
                WHERE id = NEW.adjustment_id
            )
              AND pa.installment_id = NEW.installment_id
        ), 0) - COALESCE((
            SELECT SUM(aa.amount)
            FROM payment_adjustment_allocations aa
            JOIN payment_adjustments adj
                ON adj.id = aa.adjustment_id
            WHERE adj.original_payment_id = (
                SELECT original_payment_id
                FROM payment_adjustments
                WHERE id = NEW.adjustment_id
            )
              AND aa.installment_id = NEW.installment_id
        ), 0)
        THEN RAISE(ABORT, 'adjustment exceeds remaining payment allocation')
    END;
END;

CREATE TRIGGER d1_payment_adjustment_allocations_no_update
BEFORE UPDATE ON payment_adjustment_allocations
BEGIN
    SELECT RAISE(ABORT, 'adjustment allocations are immutable');
END;

CREATE TRIGGER d1_payment_adjustment_allocations_no_delete
BEFORE DELETE ON payment_adjustment_allocations
BEGIN
    SELECT RAISE(ABORT, 'adjustment allocations cannot be deleted');
END;

CREATE TRIGGER d1_receipts_no_update
BEFORE UPDATE ON receipts
BEGIN
    SELECT RAISE(ABORT, 'receipts are immutable');
END;

CREATE TRIGGER d1_receipts_no_delete
BEFORE DELETE ON receipts
BEGIN
    SELECT RAISE(ABORT, 'receipts cannot be deleted');
END;
"""


def build_migrations() -> dict[str, str]:
    """Compile model tables to SQLite DDL, using paise for every currency amount."""
    d1_metadata = MetaData()
    copied_tables = {
        table.name: table.to_metadata(d1_metadata)
        for table in Base.metadata.sorted_tables
    }

    for table in copied_tables.values():
        # Table constraints are stored in a set; stabilize SQL output across runs.
        constraints = sorted(
            table.constraints,
            key=lambda constraint: (
                type(constraint).__name__,
                constraint.name or "",
                tuple(column.name for column in constraint.columns),
                str(getattr(constraint, "sqltext", "")),
            ),
        )
        for order, constraint in enumerate(constraints):
            setattr(constraint, "_creation_order", order)

    for table_name, column_names in MONEY_COLUMNS.items():
        for column_name in sorted(column_names):
            table = copied_tables[table_name]
            column = table.c[column_name]
            column.type = Integer()
            if column.server_default is not None:
                column.server_default = DefaultClause(text("0"))
            nullable = f"{column_name} IS NULL OR " if column.nullable else ""
            table.append_constraint(
                CheckConstraint(
                    f"{nullable}typeof({column_name}) = 'integer'",
                    name=f"ck_d1_{table_name}_{column_name}_paise",
                )
            )

    generated: dict[str, str] = {}
    for filename, table_names in MIGRATION_TABLES.items():
        chunks = [
            f"-- Generated by scripts/generate_d1_migrations.py from app.models.\n"
            f"-- Financial amounts are integer paise; SQL is SQLite/D1 compatible.\n"
        ]

        for table_name in table_names:
            table = copied_tables[table_name]
            ddl = str(CreateTable(table).compile(dialect=sqlite.dialect())).rstrip()
            chunks.append(ddl + ";\n")
            indexes = sorted(table.indexes, key=lambda index: index.name or "")
            chunks.extend(
                str(CreateIndex(index).compile(dialect=sqlite.dialect())) + ";\n"
                for index in indexes
            )
        if filename == "0003_finance_modules.sql":
            chunks.append(FINANCE_TRIGGERS.strip() + "\n")
        generated[filename] = "\n".join(chunks)
    return generated


def main() -> None:
    MIGRATION_DIR.mkdir(parents=True, exist_ok=True)
    for filename, sql in build_migrations().items():
        (MIGRATION_DIR / filename).write_text(sql, encoding="utf-8")
        print(f"Wrote {MIGRATION_DIR / filename}")


if __name__ == "__main__":
    main()
