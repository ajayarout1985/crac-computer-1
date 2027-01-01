"""Verify an offline SQLite backup before planning any D1 data transfer."""

from __future__ import annotations

import argparse
import hashlib
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import app.models  # noqa: F401
from app.core.dependencies import Base

EXPECTED_ALEMBIC_REVISION = "0009_phase9_certificates"
MONEY_COLUMNS = {
    "courses": ("fee_amount",),
    "batch_students": ("agreed_fee", "discount_amount"),
    "fee_plans": ("course_fee", "admission_fee", "discount_amount"),
    "installments": ("amount",),
    "payments": ("amount",),
    "payment_allocations": ("amount",),
    "payment_adjustments": ("amount",),
    "payment_adjustment_allocations": ("amount",),
    "receipts": ("balance_after_payment",),
}


def _open_read_only(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {path}")
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _verify_database(connection: sqlite3.Connection, label: str) -> dict[str, int]:
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise ValueError(f"{label} failed SQLite integrity_check.")
    if connection.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError(f"{label} contains foreign-key violations.")

    tables = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    expected_tables = set(Base.metadata.tables) | {"alembic_version"}
    if tables != expected_tables:
        raise ValueError(f"{label} does not match the current Alembic schema.")

    revision = connection.execute(
        "SELECT version_num FROM alembic_version"
    ).fetchall()
    if [row[0] for row in revision] != [EXPECTED_ALEMBIC_REVISION]:
        raise ValueError(
            f"{label} must be at Alembic revision {EXPECTED_ALEMBIC_REVISION}."
        )

    counts: dict[str, int] = {}
    for table_name, model_table in Base.metadata.tables.items():
        quoted_table = f'"{table_name}"'
        columns = {
            row["name"] for row in connection.execute(f"PRAGMA table_info({quoted_table})")
        }
        if columns != set(model_table.columns.keys()):
            raise ValueError(f"{label} table {table_name} differs from model metadata.")
        indexes = {
            row["name"]
            for row in connection.execute(f"PRAGMA index_list({quoted_table})")
            if not row["name"].startswith("sqlite_autoindex")
        }
        if indexes != {index.name for index in model_table.indexes}:
            raise ValueError(f"{label} indexes for {table_name} differ from metadata.")
        counts[table_name] = connection.execute(
            f"SELECT COUNT(*) FROM {quoted_table}"
        ).fetchone()[0]

    _verify_money_precision(connection, label)
    _verify_ledger(connection, label)
    return counts


def _to_paise(value: str, label: str) -> int:
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{label} contains an invalid financial amount.") from exc
    if not amount.is_finite() or amount * 100 != (amount * 100).to_integral_value():
        raise ValueError(f"{label} contains an amount that is not exact paise.")
    return int(amount * 100)


def _verify_money_precision(connection: sqlite3.Connection, label: str) -> None:
    for table_name, columns in MONEY_COLUMNS.items():
        for column_name in columns:
            values = connection.execute(
                f'SELECT CAST("{column_name}" AS TEXT) FROM "{table_name}" '
                f'WHERE "{column_name}" IS NOT NULL'
            )
            for value, in values:
                _to_paise(value, f"{label}.{table_name}.{column_name}")


def _money_rows(
    connection: sqlite3.Connection, query: str, fields: tuple[int, ...]
) -> list[tuple[Any, ...]]:
    rows = []
    for row in connection.execute(query):
        values = list(row)
        for field in fields:
            values[field] = _to_paise(str(values[field]), "financial ledger")
        rows.append(tuple(values))
    return rows


def _verify_ledger(connection: sqlite3.Connection, label: str) -> None:
    payments = dict(
        _money_rows(
            connection,
            "SELECT id, CAST(amount AS TEXT) FROM payments",
            (1,),
        )
    )
    allocated_by_payment: dict[str, int] = {}
    for payment_id, amount_paise in _money_rows(
        connection,
        "SELECT payment_id, CAST(amount AS TEXT) FROM payment_allocations",
        (1,),
    ):
        allocated_by_payment[payment_id] = (
            allocated_by_payment.get(payment_id, 0) + amount_paise
        )
    for payment_id, amount in allocated_by_payment.items():
        if payment_id not in payments or amount != payments[payment_id]:
            raise ValueError(f"{label} has a payment/allocation total mismatch.")
    if set(allocated_by_payment) != set(payments):
        raise ValueError(f"{label} contains a posted payment without allocations.")

    adjustments = dict(
        (
            adjustment_id,
            (payment_id, amount_paise),
        )
        for adjustment_id, payment_id, amount_paise in _money_rows(
            connection,
            "SELECT id, original_payment_id, CAST(amount AS TEXT) "
            "FROM payment_adjustments",
            (2,),
        )
    )
    adjusted_by_payment: dict[str, int] = {}
    for payment_id, amount in adjustments.values():
        adjusted_by_payment[payment_id] = adjusted_by_payment.get(payment_id, 0) + amount
    if any(
        payment_id not in payments or amount > payments[payment_id]
        for payment_id, amount in adjusted_by_payment.items()
    ):
        raise ValueError(f"{label} has adjustments exceeding a posted payment.")

    allocated_by_adjustment: dict[str, int] = {}
    for adjustment_id, amount in _money_rows(
        connection,
        "SELECT adjustment_id, CAST(amount AS TEXT) "
        "FROM payment_adjustment_allocations",
        (1,),
    ):
        allocated_by_adjustment[adjustment_id] = (
            allocated_by_adjustment.get(adjustment_id, 0) + amount
        )
    if any(
        allocated_by_adjustment.get(adjustment_id, 0) != amount
        for adjustment_id, (_, amount) in adjustments.items()
    ):
        raise ValueError(f"{label} has an adjustment/allocation total mismatch.")

    allocated_by_installment: dict[str, int] = {}
    for installment_id, amount in _money_rows(
        connection,
        "SELECT installment_id, CAST(amount AS TEXT) FROM payment_allocations",
        (1,),
    ):
        allocated_by_installment[installment_id] = (
            allocated_by_installment.get(installment_id, 0) + amount
        )

    adjusted_by_installment: dict[str, int] = {}
    for installment_id, amount in _money_rows(
        connection,
        "SELECT installment_id, CAST(amount AS TEXT) "
        "FROM payment_adjustment_allocations",
        (1,),
    ):
        adjusted_by_installment[installment_id] = (
            adjusted_by_installment.get(installment_id, 0) + amount
        )

    installment_amounts = dict(
        _money_rows(
            connection,
            "SELECT id, CAST(amount AS TEXT) FROM installments",
            (1,),
        )
    )
    installment_ids = (
        allocated_by_installment.keys() | adjusted_by_installment.keys()
    )
    for installment_id in installment_ids:
        allocated = allocated_by_installment.get(installment_id, 0)
        reversed_amount = adjusted_by_installment.get(installment_id, 0)
        amount = installment_amounts.get(installment_id)
        if (
            amount is None
            or reversed_amount > allocated
            or allocated > amount + reversed_amount
        ):
            raise ValueError(f"{label} has an inconsistent installment ledger.")


def _fingerprint(connection: sqlite3.Connection, table_name: str) -> str:
    table = Base.metadata.tables[table_name]
    primary_key = [column.name for column in table.primary_key.columns]
    order_by = ", ".join(f'"{column}"' for column in primary_key)
    digest = hashlib.sha256()
    for row in connection.execute(f'SELECT * FROM "{table_name}" ORDER BY {order_by}'):
        digest.update(repr(tuple(row)).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def verify_backup(source_path: Path, backup_path: Path) -> dict[str, int]:
    """Verify source and backup snapshots without writing to either database."""
    if source_path.resolve() == backup_path.resolve():
        raise ValueError("Source and backup must be separate files.")
    source = _open_read_only(source_path)
    backup = _open_read_only(backup_path)
    try:
        source.execute("BEGIN")
        backup.execute("BEGIN")
        source_counts = _verify_database(source, "source")
        backup_counts = _verify_database(backup, "backup")
        if source_counts != backup_counts:
            raise ValueError("Source and backup table counts do not match.")
        for table_name in sorted(Base.metadata.tables):
            if _fingerprint(source, table_name) != _fingerprint(backup, table_name):
                raise ValueError(f"Source and backup data differ in {table_name}.")
        return source_counts
    finally:
        source.close()
        backup.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Read-only verification of the SQLite source and its backup."
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--backup", type=Path, required=True)
    args = parser.parse_args()
    counts = verify_backup(args.source, args.backup)
    print(
        f"Backup verified read-only at {EXPECTED_ALEMBIC_REVISION}; "
        f"{len(counts)} application tables match."
    )


if __name__ == "__main__":
    main()
