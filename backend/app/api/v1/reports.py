"""Phase 10 financial reporting and CSV/PDF export endpoints."""

from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from app.core.auth import DbSession, require_roles
from app.models import Role, User
from app.schemas.reports import (
    AdjustmentsReport,
    CourseCollectionsReport,
    DailyCollectionsReport,
    DiscountsReport,
    ExportFormat,
    OutstandingReport,
    PaymentMethodSummaryReport,
    ReportKind,
    StudentLedgerReport,
)
from app.services.report_exporter import build_csv_bytes, build_pdf_table_bytes
from app.services.reports_service import ReportsService

router = APIRouter(prefix="/reports", tags=["reports"])

FinanceActor = Annotated[
    User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN, Role.ACCOUNTANT))
]


def _default_dates(
    date_from: date | None, date_to: date | None
) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    return date_from or today.replace(day=1), date_to or today


@router.get("/collections/daily", response_model=DailyCollectionsReport)
def get_daily_collections(
    db: DbSession,
    _: FinanceActor,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DailyCollectionsReport:
    d_from, d_to = _default_dates(date_from, date_to)
    return ReportsService.daily_collections(db, d_from, d_to)


@router.get("/payment-methods", response_model=PaymentMethodSummaryReport)
def get_payment_method_summary(
    db: DbSession,
    _: FinanceActor,
    date_from: date | None = None,
    date_to: date | None = None,
) -> PaymentMethodSummaryReport:
    d_from, d_to = _default_dates(date_from, date_to)
    return ReportsService.payment_method_summary(db, d_from, d_to)


@router.get("/courses", response_model=CourseCollectionsReport)
def get_course_collections(
    db: DbSession,
    _: FinanceActor,
    date_from: date | None = None,
    date_to: date | None = None,
) -> CourseCollectionsReport:
    d_from, d_to = _default_dates(date_from, date_to)
    return ReportsService.course_wise_collections(db, d_from, d_to)


@router.get("/students/{student_id}/ledger", response_model=StudentLedgerReport)
def get_student_ledger(
    student_id: UUID,
    db: DbSession,
    _: FinanceActor,
) -> StudentLedgerReport:
    return ReportsService.student_ledger(db, student_id)


@router.get("/outstanding", response_model=OutstandingReport)
def get_outstanding_report(
    db: DbSession,
    _: FinanceActor,
    as_of_date: date | None = None,
    overdue_only: bool = False,
) -> OutstandingReport:
    return ReportsService.outstanding_report(
        db, as_of_date=as_of_date, overdue_only=overdue_only
    )


@router.get("/adjustments", response_model=AdjustmentsReport)
def get_adjustments_report(
    db: DbSession,
    _: FinanceActor,
    date_from: date | None = None,
    date_to: date | None = None,
) -> AdjustmentsReport:
    d_from, d_to = _default_dates(date_from, date_to)
    return ReportsService.adjustments_report(db, d_from, d_to)


@router.get("/discounts", response_model=DiscountsReport)
def get_discounts_report(
    db: DbSession,
    _: FinanceActor,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DiscountsReport:
    d_from, d_to = _default_dates(date_from, date_to)
    return ReportsService.discounts_report(db, d_from, d_to)


@router.get("/{report_kind}/export")
def export_report(
    report_kind: ReportKind,
    db: DbSession,
    _: FinanceActor,
    format: Annotated[ExportFormat, Query()] = "csv",
    date_from: date | None = None,
    date_to: date | None = None,
    as_of_date: date | None = None,
    overdue_only: bool = False,
    student_id: UUID | None = None,
) -> Response:
    d_from, d_to = _default_dates(date_from, date_to)
    subtitle = f"Period: {d_from.isoformat()} to {d_to.isoformat()} (UTC)"
    summary_lines: list[str] = []

    if report_kind == "collections":
        rep = ReportsService.daily_collections(db, d_from, d_to)
        title = "Daily Collections Report"
        headers = ["Date", "Payments", "Gross (INR)", "Adjustments", "Refund/Rev (INR)", "Net (INR)"]
        rows = [
            [r.date.isoformat(), r.payment_count, f"{r.gross_amount:.2f}", r.adjustment_count, f"{r.adjustment_amount:.2f}", f"{r.net_amount:.2f}"]
            for r in rep.rows
        ]
        t = rep.totals
        summary_lines = [
            f"Gross: INR {t.gross_collections:.2f} | Adjustments: INR {t.total_adjustments:.2f} | Net: INR {t.net_collections:.2f} | Reconciled: {t.is_reconciled}"
        ]
    elif report_kind == "payment-methods":
        rep_pm = ReportsService.payment_method_summary(db, d_from, d_to)
        title = "Payment Method Summary"
        headers = ["Method", "Payments", "Gross (INR)", "Adjustments (INR)", "Net (INR)"]
        rows = [
            [r.payment_method, r.payment_count, f"{r.gross_amount:.2f}", f"{r.adjustment_amount:.2f}", f"{r.net_amount:.2f}"]
            for r in rep_pm.rows
        ]
        t = rep_pm.totals
        summary_lines = [
            f"Total Gross: INR {t.gross_collections:.2f} | Adjustments: INR {t.total_adjustments:.2f} | Net: INR {t.net_collections:.2f}"
        ]
    elif report_kind == "courses":
        rep_c = ReportsService.course_wise_collections(db, d_from, d_to)
        title = "Course-wise Collections Report"
        headers = ["Code", "Course", "Payments", "Gross (INR)", "Adjustments (INR)", "Net (INR)"]
        rows = [
            [r.course_code, r.course_title, r.payment_count, f"{r.gross_amount:.2f}", f"{r.adjustment_amount:.2f}", f"{r.net_amount:.2f}"]
            for r in rep_c.rows
        ]
        t = rep_c.totals
        summary_lines = [
            f"Total Gross: INR {t.gross_collections:.2f} | Adjustments: INR {t.total_adjustments:.2f} | Net: INR {t.net_collections:.2f}"
        ]
    elif report_kind == "outstanding":
        rep_o = ReportsService.outstanding_report(
            db, as_of_date=as_of_date, overdue_only=overdue_only
        )
        title = "Overdue Installments Report" if overdue_only else "Outstanding Dues Report"
        subtitle = f"As of: {rep_o.as_of_date.isoformat()} (UTC)"
        headers = ["Admission #", "Student", "Course", "Batch", "Inst #", "Due Date", "Remaining (INR)", "Days Overdue"]
        rows = [
            [r.admission_number, r.student_name, r.course_title, r.batch_code, r.installment_sequence, r.due_date.isoformat(), f"{r.remaining_amount:.2f}", r.days_overdue]
            for r in rep_o.rows
        ]
        summary_lines = [
            f"Total Outstanding: INR {rep_o.total_outstanding_amount:.2f} | Total Overdue: INR {rep_o.total_overdue_amount:.2f} ({rep_o.overdue_count} overdue)"
        ]
    elif report_kind == "adjustments":
        rep_a = ReportsService.adjustments_report(db, d_from, d_to)
        title = "Refunds & Reversals Report"
        headers = ["Adj #", "Type", "Date (UTC)", "Orig Pay #", "Student", "Amount (INR)", "Reason"]
        rows = [
            [r.adjustment_number, r.adjustment_type, r.occurred_at.strftime("%Y-%m-%d %H:%M"), r.original_payment_number, r.student_name, f"{r.amount:.2f}", r.reason]
            for r in rep_a.rows
        ]
        summary_lines = [f"Total Adjustments: INR {rep_a.total_amount:.2f} ({rep_a.count} entries)"]
    elif report_kind == "discounts":
        rep_d = ReportsService.discounts_report(db, d_from, d_to)
        title = "Discounts & Scholarships Report"
        headers = ["Admission #", "Student", "Course", "Gross (INR)", "Discount (INR)", "Net (INR)", "Reason"]
        rows = [
            [r.admission_number, r.student_name, r.course_title, f"{r.gross_fee:.2f}", f"{r.discount_amount:.2f}", f"{r.net_payable:.2f}", r.discount_reason or ""]
            for r in rep_d.rows
        ]
        summary_lines = [f"Total Discounts: INR {rep_d.total_discount_amount:.2f} ({rep_d.count} plans)"]
    else:
        if student_id is None:
            raise HTTPException(
                status_code=422, detail="student_id is required to export student-ledger."
            )
        rep_s = ReportsService.student_ledger(db, student_id)
        title = f"Student Ledger — {rep_s.admission_number} {rep_s.full_name}"
        subtitle = f"Net Payable: INR {rep_s.total_net_payable:.2f} | Net Collected: INR {rep_s.net_collected:.2f} | Outstanding: INR {rep_s.outstanding_balance:.2f}"
        headers = ["Date (UTC)", "Type", "Ref #", "Batch", "Method", "Payment (INR)", "Adjustment (INR)", "Running Net (INR)"]
        rows = [
            [e.occurred_at.strftime("%Y-%m-%d %H:%M"), e.entry_type, e.reference_number, e.batch_code, e.payment_method or "", f"{e.credit_payment:.2f}", f"{e.debit_adjustment:.2f}", f"{e.running_net_collected:.2f}"]
            for e in rep_s.entries
        ]
        summary_lines = [subtitle]

    filename = f"crac-{report_kind}-{d_from.isoformat()}-to-{d_to.isoformat()}.{format}"
    headers_resp = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    if format == "csv":
        return Response(
            content=build_csv_bytes(headers, rows),
            media_type="text/csv; charset=utf-8",
            headers=headers_resp,
        )
    return Response(
        content=build_pdf_table_bytes(title, subtitle, headers, rows, summary_lines),
        media_type="application/pdf",
        headers=headers_resp,
    )
