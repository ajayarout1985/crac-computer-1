"""Phase 10 financial reporting & reconciliation service (Decimal-exact, UTC boundaries)."""

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models import (
    Batch,
    BatchStudent,
    Course,
    FeePlan,
    Installment,
    Payment,
    PaymentAdjustment,
    PaymentAdjustmentAllocation,
    PaymentAllocation,
    StudentProfile,
)
from app.schemas.finance import quantize_money
from app.schemas.reports import (
    AdjustmentReportRow,
    AdjustmentsReport,
    CourseCollectionRow,
    CourseCollectionsReport,
    DailyCollectionRow,
    DailyCollectionsReport,
    DiscountReportRow,
    DiscountsReport,
    OutstandingInstallmentRow,
    OutstandingReport,
    PaymentMethodSummaryReport,
    PaymentMethodSummaryRow,
    ReconciliationTotals,
    StudentLedgerEntry,
    StudentLedgerReport,
)

ZERO = Decimal("0.00")


def _validate_range(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    if date_from > date_to:
        raise HTTPException(
            status_code=422, detail="date_from must be on or before date_to."
        )
    if (date_to - date_from).days > 366:
        raise HTTPException(
            status_code=422, detail="Date range cannot exceed 366 days."
        )
    start = datetime.combine(date_from, time.min, tzinfo=UTC)
    end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=UTC)
    return start, end


def _to_utc_date(dt: datetime) -> date:
    if dt.tzinfo is None:
        return dt.date()
    return dt.astimezone(UTC).date()


def _reconciliation(
    db: Session,
    date_from: date,
    date_to: date,
    start: datetime,
    end: datetime,
    *,
    gross: Decimal,
    adj: Decimal,
    payment_count: int,
    adj_count: int,
) -> ReconciliationTotals:
    ledger_gross_raw = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.paid_at >= start, Payment.paid_at < end
        )
    )
    ledger_adj_raw = db.scalar(
        select(func.coalesce(func.sum(PaymentAdjustment.amount), 0)).where(
            PaymentAdjustment.occurred_at >= start,
            PaymentAdjustment.occurred_at < end,
        )
    )
    lg = quantize_money(Decimal(str(ledger_gross_raw or 0)))
    la = quantize_money(Decimal(str(ledger_adj_raw or 0)))
    g = quantize_money(gross)
    a = quantize_money(adj)
    net = quantize_money(g - a)
    lnet = quantize_money(lg - la)
    return ReconciliationTotals(
        date_from=date_from,
        date_to=date_to,
        currency=settings.default_currency,
        gross_collections=g,
        total_adjustments=a,
        net_collections=net,
        payment_count=payment_count,
        adjustment_count=adj_count,
        ledger_gross_sum=lg,
        ledger_adjustment_sum=la,
        ledger_net_sum=lnet,
        is_reconciled=(g == lg and a == la and net == lnet),
    )


def _installment_ledger(
    db: Session, inst_ids: list[UUID]
) -> dict[UUID, Decimal]:
    if not inst_ids:
        return {}
    alloc_rows = db.execute(
        select(
            PaymentAllocation.installment_id,
            func.coalesce(func.sum(PaymentAllocation.amount), 0),
        )
        .where(PaymentAllocation.installment_id.in_(inst_ids))
        .group_by(PaymentAllocation.installment_id)
    ).all()
    rev_rows = db.execute(
        select(
            PaymentAdjustmentAllocation.installment_id,
            func.coalesce(func.sum(PaymentAdjustmentAllocation.amount), 0),
        )
        .where(PaymentAdjustmentAllocation.installment_id.in_(inst_ids))
        .group_by(PaymentAdjustmentAllocation.installment_id)
    ).all()
    alloc_map = {i: quantize_money(Decimal(str(v))) for i, v in alloc_rows}
    rev_map = {i: quantize_money(Decimal(str(v))) for i, v in rev_rows}
    return {
        i: quantize_money(alloc_map.get(i, ZERO) - rev_map.get(i, ZERO))
        for i in inst_ids
    }


class ReportsService:
    @staticmethod
    def daily_collections(
        db: Session, date_from: date, date_to: date
    ) -> DailyCollectionsReport:
        start, end = _validate_range(date_from, date_to)
        payments = list(
            db.scalars(
                select(Payment).where(Payment.paid_at >= start, Payment.paid_at < end)
            )
        )
        adjustments = list(
            db.scalars(
                select(PaymentAdjustment).where(
                    PaymentAdjustment.occurred_at >= start,
                    PaymentAdjustment.occurred_at < end,
                )
            )
        )

        buckets: dict[date, dict[str, object]] = defaultdict(
            lambda: {"pc": 0, "gross": ZERO, "ac": 0, "adj": ZERO}
        )
        total_gross = ZERO
        total_adj = ZERO
        for p in payments:
            d = _to_utc_date(p.paid_at)
            buckets[d]["pc"] = int(buckets[d]["pc"]) + 1  # type: ignore[arg-type]
            buckets[d]["gross"] = buckets[d]["gross"] + quantize_money(p.amount)  # type: ignore[operator]
            total_gross += quantize_money(p.amount)
        for a in adjustments:
            d = _to_utc_date(a.occurred_at)
            buckets[d]["ac"] = int(buckets[d]["ac"]) + 1  # type: ignore[arg-type]
            buckets[d]["adj"] = buckets[d]["adj"] + quantize_money(a.amount)  # type: ignore[operator]
            total_adj += quantize_money(a.amount)

        rows = [
            DailyCollectionRow(
                date=d,
                payment_count=int(b["pc"]),  # type: ignore[arg-type]
                gross_amount=quantize_money(b["gross"]),  # type: ignore[arg-type]
                adjustment_count=int(b["ac"]),  # type: ignore[arg-type]
                adjustment_amount=quantize_money(b["adj"]),  # type: ignore[arg-type]
                net_amount=quantize_money(b["gross"] - b["adj"]),  # type: ignore[operator]
            )
            for d, b in sorted(buckets.items())
        ]
        totals = _reconciliation(
            db,
            date_from,
            date_to,
            start,
            end,
            gross=total_gross,
            adj=total_adj,
            payment_count=len(payments),
            adj_count=len(adjustments),
        )
        return DailyCollectionsReport(totals=totals, rows=rows)

    @staticmethod
    def payment_method_summary(
        db: Session, date_from: date, date_to: date
    ) -> PaymentMethodSummaryReport:
        start, end = _validate_range(date_from, date_to)
        payments = list(
            db.scalars(
                select(Payment).where(Payment.paid_at >= start, Payment.paid_at < end)
            )
        )
        adjustments = list(
            db.scalars(
                select(PaymentAdjustment)
                .options(selectinload(PaymentAdjustment.original_payment))
                .where(
                    PaymentAdjustment.occurred_at >= start,
                    PaymentAdjustment.occurred_at < end,
                )
            )
        )

        buckets: dict[str, dict[str, object]] = defaultdict(
            lambda: {"pc": 0, "gross": ZERO, "adj": ZERO}
        )
        total_gross = ZERO
        total_adj = ZERO
        for p in payments:
            b = buckets[p.payment_method]
            b["pc"] = int(b["pc"]) + 1  # type: ignore[arg-type]
            b["gross"] = b["gross"] + quantize_money(p.amount)  # type: ignore[operator]
            total_gross += quantize_money(p.amount)
        for a in adjustments:
            method = a.original_payment.payment_method
            b = buckets[method]
            b["adj"] = b["adj"] + quantize_money(a.amount)  # type: ignore[operator]
            total_adj += quantize_money(a.amount)

        rows = [
            PaymentMethodSummaryRow(
                payment_method=m,  # type: ignore[arg-type]
                payment_count=int(b["pc"]),  # type: ignore[arg-type]
                gross_amount=quantize_money(b["gross"]),  # type: ignore[arg-type]
                adjustment_amount=quantize_money(b["adj"]),  # type: ignore[arg-type]
                net_amount=quantize_money(b["gross"] - b["adj"]),  # type: ignore[operator]
            )
            for m, b in sorted(buckets.items())
        ]
        totals = _reconciliation(
            db,
            date_from,
            date_to,
            start,
            end,
            gross=total_gross,
            adj=total_adj,
            payment_count=len(payments),
            adj_count=len(adjustments),
        )
        return PaymentMethodSummaryReport(totals=totals, rows=rows)

    @staticmethod
    def course_wise_collections(
        db: Session, date_from: date, date_to: date
    ) -> CourseCollectionsReport:
        start, end = _validate_range(date_from, date_to)
        payments = list(
            db.scalars(
                select(Payment)
                .options(
                    selectinload(Payment.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course)
                )
                .where(Payment.paid_at >= start, Payment.paid_at < end)
            )
        )
        adjustments = list(
            db.scalars(
                select(PaymentAdjustment)
                .options(
                    selectinload(PaymentAdjustment.original_payment)
                    .selectinload(Payment.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course)
                )
                .where(
                    PaymentAdjustment.occurred_at >= start,
                    PaymentAdjustment.occurred_at < end,
                )
            )
        )

        buckets: dict[UUID, dict[str, object]] = {}
        total_gross = ZERO
        total_adj = ZERO

        def _ensure_course(course: Course) -> dict[str, object]:
            if course.id not in buckets:
                buckets[course.id] = {
                    "code": course.code,
                    "title": course.title,
                    "pc": 0,
                    "gross": ZERO,
                    "adj": ZERO,
                }
            return buckets[course.id]

        for p in payments:
            c = p.enrolment.batch.course
            b = _ensure_course(c)
            b["pc"] = int(b["pc"]) + 1  # type: ignore[arg-type]
            b["gross"] = b["gross"] + quantize_money(p.amount)  # type: ignore[operator]
            total_gross += quantize_money(p.amount)

        for a in adjustments:
            c = a.original_payment.enrolment.batch.course
            b = _ensure_course(c)
            b["adj"] = b["adj"] + quantize_money(a.amount)  # type: ignore[operator]
            total_adj += quantize_money(a.amount)

        rows = [
            CourseCollectionRow(
                course_id=cid,
                course_code=str(b["code"]),
                course_title=str(b["title"]),
                payment_count=int(b["pc"]),  # type: ignore[arg-type]
                gross_amount=quantize_money(b["gross"]),  # type: ignore[arg-type]
                adjustment_amount=quantize_money(b["adj"]),  # type: ignore[arg-type]
                net_amount=quantize_money(b["gross"] - b["adj"]),  # type: ignore[operator]
            )
            for cid, b in sorted(buckets.items(), key=lambda x: str(x[1]["code"]))
        ]
        totals = _reconciliation(
            db,
            date_from,
            date_to,
            start,
            end,
            gross=total_gross,
            adj=total_adj,
            payment_count=len(payments),
            adj_count=len(adjustments),
        )
        return CourseCollectionsReport(totals=totals, rows=rows)

    @staticmethod
    def student_ledger(db: Session, student_id: UUID) -> StudentLedgerReport:
        student = db.get(StudentProfile, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        plans = list(
            db.scalars(
                select(FeePlan)
                .join(BatchStudent, BatchStudent.id == FeePlan.enrolment_id)
                .where(
                    BatchStudent.student_id == student_id,
                    FeePlan.status != "cancelled",
                )
            )
        )
        total_gross = sum((p.course_fee + p.admission_fee for p in plans), ZERO)
        total_discount = sum((p.discount_amount for p in plans), ZERO)
        total_net_payable = quantize_money(total_gross - total_discount)

        payments = list(
            db.scalars(
                select(Payment)
                .options(
                    selectinload(Payment.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course),
                    selectinload(Payment.receipt),
                )
                .where(Payment.student_id == student_id)
            )
        )
        adjustments = list(
            db.scalars(
                select(PaymentAdjustment)
                .join(Payment, Payment.id == PaymentAdjustment.original_payment_id)
                .options(
                    selectinload(PaymentAdjustment.original_payment)
                    .selectinload(Payment.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course)
                )
                .where(Payment.student_id == student_id)
            )
        )

        raw_events: list[tuple[datetime, str, StudentLedgerEntry]] = []
        for p in payments:
            raw_events.append(
                (
                    p.paid_at,
                    f"0-{p.payment_number}",
                    StudentLedgerEntry(
                        occurred_at=p.paid_at,
                        entry_type="payment",
                        reference_number=p.payment_number,
                        receipt_number=p.receipt.receipt_number if p.receipt else None,
                        course_title=p.enrolment.batch.course.title,
                        batch_code=p.enrolment.batch.code,
                        payment_method=p.payment_method,
                        debit_adjustment=ZERO,
                        credit_payment=quantize_money(p.amount),
                        running_net_collected=ZERO,
                        note=p.notes or p.reference_number,
                    ),
                )
            )
        for a in adjustments:
            op = a.original_payment
            raw_events.append(
                (
                    a.occurred_at,
                    f"1-{a.adjustment_number}",
                    StudentLedgerEntry(
                        occurred_at=a.occurred_at,
                        entry_type=a.adjustment_type,  # type: ignore[arg-type]
                        reference_number=a.adjustment_number,
                        receipt_number=None,
                        course_title=op.enrolment.batch.course.title,
                        batch_code=op.enrolment.batch.code,
                        payment_method=op.payment_method,
                        debit_adjustment=quantize_money(a.amount),
                        credit_payment=ZERO,
                        running_net_collected=ZERO,
                        note=a.reason,
                    ),
                )
            )

        raw_events.sort(key=lambda item: (item[0].replace(tzinfo=UTC) if item[0].tzinfo is None else item[0].astimezone(UTC), item[1]))
        running = ZERO
        total_paid = ZERO
        total_adj = ZERO
        entries: list[StudentLedgerEntry] = []
        for _, _, entry in raw_events:
            running = quantize_money(
                running + entry.credit_payment - entry.debit_adjustment
            )
            total_paid += entry.credit_payment
            total_adj += entry.debit_adjustment
            entries.append(
                entry.model_copy(update={"running_net_collected": running})
            )

        net_collected = quantize_money(total_paid - total_adj)
        return StudentLedgerReport(
            student_id=student.id,
            admission_number=student.admission_number,
            full_name=student.full_name,
            currency=settings.default_currency,
            total_gross_fee=quantize_money(total_gross),
            total_discount=quantize_money(total_discount),
            total_net_payable=total_net_payable,
            total_payments=quantize_money(total_paid),
            total_adjustments=quantize_money(total_adj),
            net_collected=net_collected,
            outstanding_balance=quantize_money(total_net_payable - net_collected),
            entries=entries,
        )

    @staticmethod
    def outstanding_report(
        db: Session,
        *,
        as_of_date: date | None = None,
        overdue_only: bool = False,
    ) -> OutstandingReport:
        ref_date = as_of_date or datetime.now(UTC).date()
        installments = list(
            db.scalars(
                select(Installment)
                .join(FeePlan, FeePlan.id == Installment.fee_plan_id)
                .options(
                    selectinload(Installment.fee_plan)
                    .selectinload(FeePlan.enrolment)
                    .selectinload(BatchStudent.student),
                    selectinload(Installment.fee_plan)
                    .selectinload(FeePlan.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course),
                )
                .where(
                    FeePlan.status != "cancelled",
                    Installment.status != "waived",
                )
                .order_by(Installment.due_date.asc(), Installment.sequence.asc())
            )
        )
        net_paid_map = _installment_ledger(db, [i.id for i in installments])
        rows: list[OutstandingInstallmentRow] = []
        total_out = ZERO
        total_overdue = ZERO
        overdue_count = 0

        for inst in installments:
            net_paid = net_paid_map.get(inst.id, ZERO)
            remaining = max(ZERO, quantize_money(inst.amount - net_paid))
            if remaining <= ZERO:
                continue
            is_overdue = inst.due_date < ref_date
            days_overdue = (ref_date - inst.due_date).days if is_overdue else 0
            total_out += remaining
            if is_overdue:
                total_overdue += remaining
                overdue_count += 1
            if overdue_only and not is_overdue:
                continue
            enrol = inst.fee_plan.enrolment
            rows.append(
                OutstandingInstallmentRow(
                    fee_plan_id=inst.fee_plan_id,
                    enrolment_id=enrol.id,
                    student_id=enrol.student_id,
                    admission_number=enrol.student.admission_number,
                    student_name=enrol.student.full_name,
                    course_title=enrol.batch.course.title,
                    batch_code=enrol.batch.code,
                    installment_sequence=inst.sequence,
                    installment_label=inst.label,
                    due_date=inst.due_date,
                    installment_amount=quantize_money(inst.amount),
                    net_paid_amount=net_paid,
                    remaining_amount=remaining,
                    is_overdue=is_overdue,
                    days_overdue=days_overdue,
                )
            )

        return OutstandingReport(
            as_of_date=ref_date,
            currency=settings.default_currency,
            overdue_only=overdue_only,
            total_outstanding_amount=quantize_money(total_out),
            total_overdue_amount=quantize_money(total_overdue),
            installment_count=len(rows),
            overdue_count=overdue_count,
            rows=rows,
        )

    @staticmethod
    def adjustments_report(
        db: Session, date_from: date, date_to: date
    ) -> AdjustmentsReport:
        start, end = _validate_range(date_from, date_to)
        adjustments = list(
            db.scalars(
                select(PaymentAdjustment)
                .options(
                    selectinload(PaymentAdjustment.original_payment).selectinload(
                        Payment.student
                    ),
                    selectinload(PaymentAdjustment.original_payment)
                    .selectinload(Payment.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course),
                )
                .where(
                    PaymentAdjustment.occurred_at >= start,
                    PaymentAdjustment.occurred_at < end,
                )
                .order_by(PaymentAdjustment.occurred_at.desc())
            )
        )
        rows = [
            AdjustmentReportRow(
                adjustment_id=a.id,
                adjustment_number=a.adjustment_number,
                adjustment_type=a.adjustment_type,  # type: ignore[arg-type]
                occurred_at=a.occurred_at,
                original_payment_number=a.original_payment.payment_number,
                payment_method=a.original_payment.payment_method,  # type: ignore[arg-type]
                admission_number=a.original_payment.student.admission_number,
                student_name=a.original_payment.student.full_name,
                course_title=a.original_payment.enrolment.batch.course.title,
                batch_code=a.original_payment.enrolment.batch.code,
                amount=quantize_money(a.amount),
                reason=a.reason,
            )
            for a in adjustments
        ]
        total = sum((r.amount for r in rows), ZERO)
        return AdjustmentsReport(
            date_from=date_from,
            date_to=date_to,
            currency=settings.default_currency,
            total_amount=quantize_money(total),
            count=len(rows),
            rows=rows,
        )

    @staticmethod
    def discounts_report(
        db: Session, date_from: date, date_to: date
    ) -> DiscountsReport:
        start, end = _validate_range(date_from, date_to)
        plans = list(
            db.scalars(
                select(FeePlan)
                .options(
                    selectinload(FeePlan.enrolment).selectinload(BatchStudent.student),
                    selectinload(FeePlan.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course),
                )
                .where(
                    FeePlan.discount_amount > 0,
                    FeePlan.created_at >= start,
                    FeePlan.created_at < end,
                )
                .order_by(FeePlan.created_at.desc())
            )
        )
        rows = [
            DiscountReportRow(
                fee_plan_id=p.id,
                admission_number=p.enrolment.student.admission_number,
                student_name=p.enrolment.student.full_name,
                course_title=p.enrolment.batch.course.title,
                batch_code=p.enrolment.batch.code,
                gross_fee=quantize_money(p.course_fee + p.admission_fee),
                discount_amount=quantize_money(p.discount_amount),
                net_payable=quantize_money(
                    p.course_fee + p.admission_fee - p.discount_amount
                ),
                discount_reason=p.discount_reason,
                approved_at=p.discount_approved_at,
            )
            for p in plans
        ]
        total = sum((r.discount_amount for r in rows), ZERO)
        return DiscountsReport(
            date_from=date_from,
            date_to=date_to,
            currency=settings.default_currency,
            total_discount_amount=quantize_money(total),
            count=len(rows),
            rows=rows,
        )
