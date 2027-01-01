"""Paise-exact financial repositories for Cloudflare D1."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import uuid4

from app.repositories.d1.session import D1Database, D1Statement, database_id


def rupees_to_paise(amount: Decimal) -> int:
    """Convert exact two-decimal rupees to integer paise without float arithmetic."""
    if not isinstance(amount, Decimal) or not amount.is_finite():
        raise TypeError("Financial amounts must be finite Decimal values.")
    paise = amount * 100
    if paise != paise.to_integral_value():
        raise ValueError("Financial amount has precision smaller than one paise.")
    return int(paise)


def paise_to_rupees(amount_paise: int) -> Decimal:
    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int):
        raise TypeError("Stored financial amounts must be integer paise.")
    return (Decimal(amount_paise) / Decimal(100)).quantize(Decimal("0.01"))


@dataclass(frozen=True)
class PaymentAllocation:
    installment_id: object
    amount: Decimal


@dataclass(frozen=True)
class InstallmentBalance:
    installment_id: str
    amount_paise: int
    allocated_paise: int
    reversed_paise: int
    remaining_paise: int
    status: str


class D1FinanceRepository:
    """Persists ledger rows; balances are always derived from allocations."""

    def __init__(self, db: D1Database) -> None:
        self._db = db

    async def record_payment(
        self,
        *,
        payment_id: object,
        payment_number: str,
        enrolment_id: object,
        student_id: object,
        amount: Decimal,
        currency: str,
        payment_method: str,
        reference_number: str | None,
        provider: str,
        paid_at: str,
        idempotency_key: str | None,
        request_fingerprint: str | None,
        notes: str | None,
        recorded_by_id: object | None,
        created_at: str,
        allocations: Sequence[PaymentAllocation],
    ) -> Any:
        amount_paise = rupees_to_paise(amount)
        if amount_paise <= 0 or not allocations:
            raise ValueError("A posted payment needs a positive amount and allocations.")

        seen: set[str] = set()
        allocation_paise = 0
        prepared_allocations: list[tuple[str, int]] = []
        for allocation in allocations:
            installment_id = database_id(allocation.installment_id)
            if installment_id in seen:
                raise ValueError("A payment may allocate once per installment.")
            seen.add(installment_id)
            allocation_amount = rupees_to_paise(allocation.amount)
            if allocation_amount <= 0:
                raise ValueError("Payment allocations must be positive.")
            allocation_paise += allocation_amount
            prepared_allocations.append((installment_id, allocation_amount))
        if allocation_paise != amount_paise:
            raise ValueError("Payment allocation total must equal the posted amount.")

        payment_key = database_id(payment_id)
        statements: list[D1Statement] = [
            self._db.prepare(
                """
                INSERT INTO payments (
                    id, payment_number, enrolment_id, student_id, amount, currency,
                    payment_method, reference_number, provider, paid_at, status,
                    idempotency_key, request_fingerprint, notes, recorded_by_id,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'posted', ?, ?, ?, ?, ?)
                """,
                (
                    payment_key,
                    payment_number,
                    database_id(enrolment_id),
                    database_id(student_id),
                    amount_paise,
                    currency,
                    payment_method,
                    reference_number,
                    provider,
                    paid_at,
                    idempotency_key,
                    request_fingerprint,
                    notes,
                    database_id(recorded_by_id)
                    if recorded_by_id is not None
                    else None,
                    created_at,
                ),
            )
        ]
        for installment_id, allocation_amount in prepared_allocations:
            statements.append(
                self._db.prepare(
                    """
                    INSERT INTO payment_allocations (
                        id, payment_id, installment_id, amount, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        database_id(uuid4()),
                        payment_key,
                        installment_id,
                        allocation_amount,
                        created_at,
                    ),
                )
            )
            statements.append(self._refresh_installment_statement(installment_id))
        statements.append(
            self._refresh_fee_plan_statement(database_id(enrolment_id))
        )
        return await self._db.batch(statements)

    async def record_adjustment(
        self,
        *,
        adjustment_id: object,
        adjustment_number: str,
        original_payment_id: object,
        adjustment_type: str,
        amount: Decimal,
        currency: str,
        reason: str,
        reference_number: str | None,
        idempotency_key: str | None,
        created_by_id: object | None,
        occurred_at: str,
        created_at: str,
        allocations: Sequence[PaymentAllocation],
    ) -> Any:
        amount_paise = rupees_to_paise(amount)
        if amount_paise <= 0 or not allocations:
            raise ValueError("An adjustment needs a positive amount and allocations.")

        seen: set[str] = set()
        allocation_paise = 0
        prepared_allocations: list[tuple[str, int]] = []
        for allocation in allocations:
            installment_id = database_id(allocation.installment_id)
            if installment_id in seen:
                raise ValueError("An adjustment may allocate once per installment.")
            seen.add(installment_id)
            allocation_amount = rupees_to_paise(allocation.amount)
            if allocation_amount <= 0:
                raise ValueError("Adjustment allocations must be positive.")
            allocation_paise += allocation_amount
            prepared_allocations.append((installment_id, allocation_amount))
        if allocation_paise != amount_paise:
            raise ValueError("Adjustment allocation total must equal its amount.")

        adjustment_key = database_id(adjustment_id)
        statements: list[D1Statement] = [
            self._db.prepare(
                """
                INSERT INTO payment_adjustments (
                    id, adjustment_number, original_payment_id, adjustment_type,
                    amount, currency, reason, reference_number, idempotency_key,
                    created_by_id, occurred_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    adjustment_key,
                    adjustment_number,
                    database_id(original_payment_id),
                    adjustment_type,
                    amount_paise,
                    currency,
                    reason,
                    reference_number,
                    idempotency_key,
                    database_id(created_by_id) if created_by_id is not None else None,
                    occurred_at,
                    created_at,
                ),
            )
        ]
        for installment_id, allocation_amount in prepared_allocations:
            statements.append(
                self._db.prepare(
                    """
                    INSERT INTO payment_adjustment_allocations (
                        id, adjustment_id, installment_id, amount, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        database_id(uuid4()),
                        adjustment_key,
                        installment_id,
                        allocation_amount,
                        created_at,
                    ),
                )
            )
            statements.append(self._refresh_installment_statement(installment_id))
        statements.append(
            self._db.prepare(
                """
                UPDATE fee_plans
                SET status = CASE
                    WHEN course_fee + admission_fee - discount_amount <= (
                        COALESCE((
                            SELECT SUM(p.amount)
                            FROM payments p
                            WHERE p.enrolment_id = fee_plans.enrolment_id
                        ), 0) - COALESCE((
                            SELECT SUM(adj.amount)
                            FROM payment_adjustments adj
                            JOIN payments p ON p.id = adj.original_payment_id
                            WHERE p.enrolment_id = fee_plans.enrolment_id
                        ), 0)
                    ) THEN 'settled'
                    ELSE 'active'
                END
                WHERE enrolment_id = (
                    SELECT enrolment_id
                    FROM payments
                    WHERE id = ?
                ) AND status <> 'cancelled'
                """,
                (database_id(original_payment_id),),
            )
        )
        return await self._db.batch(statements)

    def _refresh_installment_statement(self, installment_id: str) -> D1Statement:
        net_paid = """
            COALESCE((
                SELECT SUM(pa.amount)
                FROM payment_allocations pa
                WHERE pa.installment_id = installments.id
            ), 0) - COALESCE((
                SELECT SUM(aa.amount)
                FROM payment_adjustment_allocations aa
                WHERE aa.installment_id = installments.id
            ), 0)
        """
        return self._db.prepare(
            f"""
            UPDATE installments
            SET status = CASE
                WHEN status = 'waived' THEN status
                WHEN ({net_paid}) <= 0 THEN 'pending'
                WHEN ({net_paid}) >= amount THEN 'paid'
                ELSE 'partial'
            END
            WHERE id = ?
            """,
            (installment_id,),
        )

    def _refresh_fee_plan_statement(self, enrolment_id: str) -> D1Statement:
        return self._db.prepare(
            """
            UPDATE fee_plans
            SET status = CASE
                WHEN course_fee + admission_fee - discount_amount <= (
                    COALESCE((
                        SELECT SUM(p.amount)
                        FROM payments p
                        WHERE p.enrolment_id = fee_plans.enrolment_id
                    ), 0) - COALESCE((
                        SELECT SUM(adj.amount)
                        FROM payment_adjustments adj
                        JOIN payments p ON p.id = adj.original_payment_id
                        WHERE p.enrolment_id = fee_plans.enrolment_id
                    ), 0)
                ) THEN 'settled'
                ELSE 'active'
            END
            WHERE enrolment_id = ? AND status <> 'cancelled'
            """,
            (enrolment_id,),
        )

    async def installment_balances(
        self, fee_plan_id: object
    ) -> list[InstallmentBalance]:
        rows = await self._db.all(
            """
            SELECT i.id, i.amount AS amount_paise, i.status,
                   COALESCE((
                       SELECT SUM(pa.amount)
                       FROM payment_allocations pa
                       WHERE pa.installment_id = i.id
                   ), 0) AS allocated_paise,
                   COALESCE((
                       SELECT SUM(aa.amount)
                       FROM payment_adjustment_allocations aa
                       WHERE aa.installment_id = i.id
                   ), 0) AS reversed_paise
            FROM installments i
            WHERE i.fee_plan_id = ?
            ORDER BY i.sequence, i.id
            """,
            (database_id(fee_plan_id),),
        )
        balances: list[InstallmentBalance] = []
        for row in rows:
            amount = int(row["amount_paise"])
            allocated = int(row["allocated_paise"])
            reversed_amount = int(row["reversed_paise"])
            balances.append(
                InstallmentBalance(
                    installment_id=str(row["id"]),
                    amount_paise=amount,
                    allocated_paise=allocated,
                    reversed_paise=reversed_amount,
                    remaining_paise=max(0, amount - allocated + reversed_amount),
                    status=str(row["status"]),
                )
            )
        return balances

    async def payment_history(
        self, enrolment_id: object, *, limit: int = 50, offset: int = 0
    ) -> list[Any]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Invalid payment-history pagination.")
        return await self._db.all(
            """
            SELECT p.*,
                   COALESCE((
                       SELECT SUM(adj.amount)
                       FROM payment_adjustments adj
                       WHERE adj.original_payment_id = p.id
                   ), 0) AS adjusted_paise,
                   r.receipt_number, r.balance_after_payment AS receipt_balance_paise,
                   r.pdf_storage_path
            FROM payments p
            LEFT JOIN receipts r ON r.payment_id = p.id
            WHERE p.enrolment_id = ?
            ORDER BY p.paid_at DESC, p.id
            LIMIT ? OFFSET ?
            """,
            (database_id(enrolment_id), limit, offset),
        )

    async def record_receipt(
        self,
        *,
        receipt_id: object,
        receipt_number: str,
        payment_id: object,
        issued_at: str,
        balance_after_payment: Decimal,
        currency: str,
        pdf_storage_path: str | None,
        issued_by_id: object | None,
        created_at: str,
    ) -> Any:
        balance_paise = rupees_to_paise(balance_after_payment)
        return await self._db.run(
            """
            INSERT INTO receipts (
                id, receipt_number, payment_id, issued_at, balance_after_payment,
                currency, pdf_storage_path, issued_by_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                database_id(receipt_id),
                receipt_number,
                database_id(payment_id),
                issued_at,
                balance_paise,
                currency,
                pdf_storage_path,
                database_id(issued_by_id) if issued_by_id is not None else None,
                created_at,
            ),
        )

    async def outstanding_paise(self, fee_plan_id: object) -> int:
        row = await self._db.first(
            """
            SELECT
                fp.course_fee + fp.admission_fee - fp.discount_amount
                - COALESCE((
                    SELECT SUM(p.amount)
                    FROM payments p
                    WHERE p.enrolment_id = fp.enrolment_id
                ), 0)
                + COALESCE((
                    SELECT SUM(adj.amount)
                    FROM payment_adjustments adj
                    JOIN payments p ON p.id = adj.original_payment_id
                    WHERE p.enrolment_id = fp.enrolment_id
                ), 0) AS outstanding_paise
            FROM fee_plans fp
            WHERE fp.id = ?
            """,
            (database_id(fee_plan_id),),
        )
        if row is None:
            raise LookupError("Fee plan was not found.")
        return max(0, int(row["outstanding_paise"]))
