import re
import sqlite3
from pathlib import Path

import pytest

import app.models
from app.core.dependencies import Base
from scripts.generate_d1_migrations import build_migrations


BACKEND_DIR = Path(__file__).resolve().parents[1]
D1_MIGRATION_DIR = BACKEND_DIR / "migrations" / "versions" / "d1"
MONEY_COLUMNS = {
    "courses": "fee_amount",
    "batch_students": "agreed_fee",
    "fee_plans": "course_fee",
    "installments": "amount",
    "payments": "amount",
    "payment_allocations": "amount",
    "payment_adjustments": "amount",
    "payment_adjustment_allocations": "amount",
    "receipts": "balance_after_payment",
}


def _apply_d1_schema() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    for migration in sorted(D1_MIGRATION_DIR.glob("*.sql")):
        connection.executescript(migration.read_text(encoding="utf-8"))
    return connection


def test_d1_migrations_match_current_model_tables_columns_and_foreign_keys() -> None:
    migrations = sorted(D1_MIGRATION_DIR.glob("*.sql"))
    assert [path.name for path in migrations] == [
        "0001_initial_schema.sql",
        "0002_academic_modules.sql",
        "0003_finance_modules.sql",
        "0004_attendance_certificates.sql",
    ]
    assert {
        migration.name: migration.read_text(encoding="utf-8")
        for migration in migrations
    } == build_migrations()

    connection = _apply_d1_schema()
    try:
        actual_tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert actual_tables == set(Base.metadata.tables)

        for table_name, model_table in Base.metadata.tables.items():
            actual_columns = {
                row["name"]
                for row in connection.execute(
                    f'PRAGMA table_info("{table_name}")'
                )
            }
            assert actual_columns == set(model_table.columns.keys())
            actual_foreign_keys = connection.execute(
                f'PRAGMA foreign_key_list("{table_name}")'
            ).fetchall()
            assert len(actual_foreign_keys) == len(model_table.foreign_keys)
            actual_indexes = {
                row["name"]
                for row in connection.execute(
                    f'PRAGMA index_list("{table_name}")'
                )
                if not row["name"].startswith("sqlite_autoindex")
            }
            assert actual_indexes == {
                index.name for index in model_table.indexes
            }

        for table_name, column_name in MONEY_COLUMNS.items():
            info = {
                row["name"]: row["type"]
                for row in connection.execute(f'PRAGMA table_info("{table_name}")')
            }
            assert info[column_name] == "INTEGER"

        sql = "\n".join(path.read_text(encoding="utf-8") for path in migrations)
        assert not re.search(
            r"\b(?:SERIAL|BIGSERIAL|JSONB|BYTEA|UUID|RETURNING|ILIKE)\b",
            sql,
            flags=re.IGNORECASE,
        )
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_d1_financial_schema_preserves_posted_payments_and_enforces_allocations() -> None:
    connection = _apply_d1_schema()
    try:
        connection.executescript(
            """
            INSERT INTO users (id, email, password_hash, role)
            VALUES ('u1', 'admin@example.invalid', 'hash', 'admin');
            INSERT INTO courses (
                id, code, slug, title, category, short_description, description,
                duration, eligibility, learning_outcomes, mode
            ) VALUES (
                'c1', 'C1', 'course-one', 'Course One', 'IT', 'Summary',
                'Description', '3 months', 'Open', '[]', 'classroom'
            );
            INSERT INTO student_profiles (
                id, admission_number, full_name, phone, joining_date
            ) VALUES ('s1', 'ADM-1', 'Synthetic Student', '0000000000', '2027-01-01');
            INSERT INTO batches (
                id, code, name, course_id, start_date, end_date, schedule, capacity
            ) VALUES (
                'b1', 'BAT-1', 'Batch One', 'c1', '2027-01-01', '2027-02-01',
                'Weekdays', 10
            );
            INSERT INTO batch_students (
                id, batch_id, student_id, enrolment_date, agreed_fee, discount_amount
            ) VALUES ('e1', 'b1', 's1', '2027-01-01', 10000, 0);
            INSERT INTO fee_plans (id, enrolment_id, course_fee)
            VALUES ('f1', 'e1', 10000);
            INSERT INTO installments (id, fee_plan_id, sequence, due_date, amount)
            VALUES ('i1', 'f1', 1, '2027-01-01', 10000);
            INSERT INTO payments (
                id, payment_number, enrolment_id, student_id, amount,
                payment_method, paid_at
            ) VALUES (
                'p1', 'PAY-1', 'e1', 's1', 10000, 'cash', '2027-01-01T00:00:00Z'
            );
            INSERT INTO payment_allocations (
                id, payment_id, installment_id, amount
            ) VALUES ('pa1', 'p1', 'i1', 10000);
            """
        )

        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute("UPDATE payments SET amount = 1 WHERE id = 'p1'")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            connection.execute(
                "UPDATE fee_plans SET course_fee = 100.5 WHERE id = 'f1'"
            )
        with pytest.raises(sqlite3.IntegrityError, match="over-allocation"):
            connection.execute(
                """
                INSERT INTO payment_allocations (
                    id, payment_id, installment_id, amount
                ) VALUES ('pa2', 'p1', 'i1', 1)
                """
            )

        connection.execute(
            """
            INSERT INTO payment_adjustments (
                id, adjustment_number, original_payment_id, adjustment_type,
                amount, reason, occurred_at
            ) VALUES (
                'adj1', 'ADJ-1', 'p1', 'refund', 2500, 'Test refund',
                '2027-01-02T00:00:00Z'
            )
            """
        )
        connection.execute(
            """
            INSERT INTO payment_adjustment_allocations (
                id, adjustment_id, installment_id, amount
            ) VALUES ('aa1', 'adj1', 'i1', 2500)
            """
        )
        with pytest.raises(sqlite3.IntegrityError, match="exceeds posted payment"):
            connection.execute(
                """
                INSERT INTO payment_adjustments (
                    id, adjustment_number, original_payment_id, adjustment_type,
                    amount, reason, occurred_at
                ) VALUES (
                    'adj2', 'ADJ-2', 'p1', 'refund', 7501, 'Excess refund',
                    '2027-01-03T00:00:00Z'
                )
                """
            )

        assert (
            connection.execute(
                "SELECT amount FROM payments WHERE id = 'p1'"
            ).fetchone()["amount"]
            == 10000
        )
        assert connection.execute(
            "SELECT SUM(amount) FROM payment_allocations WHERE payment_id = 'p1'"
        ).fetchone()[0] == 10000
    finally:
        connection.close()
