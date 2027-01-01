"""Phase 7 API routers: fee plans, installments, payments, adjustments, receipts, reports."""

from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse

from app.core.auth import DbSession, require_roles
from app.models import Role, User
from app.schemas.finance import (
    FeePlanCreate,
    FeePlanRead,
    FeePlanStatus,
    FinanceReportSummary,
    PaymentAdjustmentCreate,
    PaymentCreate,
    PaymentMethod,
    PaymentRead,
    ReceiptRead,
    StudentFeeSummary,
)
from app.schemas.student import PaginatedResponse
from app.services.finance_service import (
    FinanceService,
    _build_receipt_read,
)
from app.services.receipt_renderer import resolve_receipt_pdf_path

# Strict role boundaries: Teacher NEVER gets access to financial endpoints.
AdminActor = Annotated[User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN))]
FinanceActor = Annotated[
    User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN, Role.ACCOUNTANT))
]
FeeViewActor = Annotated[
    User,
    Depends(
        require_roles(
            Role.SUPER_ADMIN, Role.ADMIN, Role.ACCOUNTANT, Role.STUDENT
        )
    ),
]
StudentOnlyOrStaffActor = Annotated[
    User,
    Depends(
        require_roles(
            Role.STUDENT, Role.ACCOUNTANT, Role.ADMIN, Role.SUPER_ADMIN
        )
    ),
]

fees_router = APIRouter(prefix="/fees", tags=["fees"])
payments_router = APIRouter(prefix="/payments", tags=["payments"])
receipts_router = APIRouter(prefix="/receipts", tags=["receipts"])
reports_router = APIRouter(prefix="/finance/reports", tags=["finance-reports"])


# ---- Fee Plans & Student Fee Portal ----


@fees_router.post("/plans", response_model=FeePlanRead, status_code=201)
def create_fee_plan(
    body: FeePlanCreate,
    db: DbSession,
    actor: FinanceActor,
) -> FeePlanRead:
    return FinanceService.create_fee_plan(db, body, actor)


@fees_router.get("/plans", response_model=PaginatedResponse[FeePlanRead])
def list_fee_plans(
    db: DbSession,
    actor: FeeViewActor,
    student_id: UUID | None = None,
    enrolment_id: UUID | None = None,
    status: FeePlanStatus | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[FeePlanRead]:
    return FinanceService.list_fee_plans(
        db,
        actor,
        student_id=student_id,
        enrolment_id=enrolment_id,
        status=status,
        page=page,
        page_size=page_size,
    )


@fees_router.get("/plans/{fee_plan_id}", response_model=FeePlanRead)
def get_fee_plan(
    fee_plan_id: UUID,
    db: DbSession,
    actor: FeeViewActor,
) -> FeePlanRead:
    return FinanceService.get_fee_plan(db, fee_plan_id, actor)


@fees_router.get("/my-summary", response_model=StudentFeeSummary)
def get_my_fee_summary(
    db: DbSession,
    actor: StudentOnlyOrStaffActor,
) -> StudentFeeSummary:
    return FinanceService.get_my_fee_summary(db, actor)


@fees_router.get("/students/{student_id}/summary", response_model=StudentFeeSummary)
def get_student_fee_summary(
    student_id: UUID,
    db: DbSession,
    actor: FeeViewActor,
) -> StudentFeeSummary:
    return FinanceService.get_student_fee_summary(db, student_id, actor)


# ---- Payments & Adjustments (Immutable Posted Records — NO DELETE/PATCH) ----


@payments_router.post("", response_model=PaymentRead, status_code=201)
def post_payment(
    body: PaymentCreate,
    response: Response,
    db: DbSession,
    actor: FinanceActor,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> PaymentRead:
    result = FinanceService.post_payment(
        db, body, actor, header_idempotency_key=idempotency_key
    )
    if result.idempotent_replay:
        response.status_code = 200
        response.headers["Idempotency-Replay"] = "true"
    return result


@payments_router.get("", response_model=PaginatedResponse[PaymentRead])
def list_payments(
    db: DbSession,
    actor: FeeViewActor,
    student_id: UUID | None = None,
    enrolment_id: UUID | None = None,
    payment_method: PaymentMethod | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[PaymentRead]:
    return FinanceService.list_payments(
        db,
        actor,
        student_id=student_id,
        enrolment_id=enrolment_id,
        payment_method=payment_method,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@payments_router.get("/{payment_id}", response_model=PaymentRead)
def get_payment(
    payment_id: UUID,
    db: DbSession,
    actor: FeeViewActor,
) -> PaymentRead:
    return FinanceService.get_payment(db, payment_id, actor)


@payments_router.post("/{payment_id}/adjustments", response_model=PaymentRead, status_code=201)
def post_payment_adjustment(
    payment_id: UUID,
    body: PaymentAdjustmentCreate,
    response: Response,
    db: DbSession,
    actor: AdminActor,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> PaymentRead:
    result = FinanceService.post_adjustment(
        db, payment_id, body, actor, header_idempotency_key=idempotency_key
    )
    if result.idempotent_replay:
        response.status_code = 200
        response.headers["Idempotency-Replay"] = "true"
    return result


# ---- Receipts ----


@receipts_router.get("/{receipt_id}", response_model=ReceiptRead)
def get_receipt(
    receipt_id: UUID,
    db: DbSession,
    actor: FeeViewActor,
) -> ReceiptRead:
    _, payment = FinanceService.get_receipt(db, receipt_id, actor)
    read = _build_receipt_read(payment)
    if read is None:
        raise HTTPException(status_code=404, detail="Receipt not found.")
    return read


@receipts_router.get("/{receipt_id}/download")
def download_receipt_pdf(
    receipt_id: UUID,
    db: DbSession,
    actor: FeeViewActor,
) -> FileResponse:
    receipt, _ = FinanceService.get_receipt(db, receipt_id, actor)
    pdf_path = resolve_receipt_pdf_path(receipt.pdf_storage_path)
    if pdf_path is None:
        raise HTTPException(status_code=404, detail="Receipt PDF file not found.")
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"{receipt.receipt_number}.pdf",
        headers={"Cache-Control": "no-store"},
    )


# ---- Financial Reports ----


@reports_router.get("/summary", response_model=FinanceReportSummary)
def get_finance_report_summary(
    db: DbSession,
    _: FinanceActor,
    date_from: date | None = None,
    date_to: date | None = None,
) -> FinanceReportSummary:
    today = datetime.now(UTC).date()
    return FinanceService.get_report_summary(
        db,
        date_from or today.replace(day=1),
        date_to or today,
    )
