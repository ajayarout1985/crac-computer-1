"""Transactional Decimal-exact financial services for Phase 7."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
import hashlib
import json
import math
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models import (
    AuditLog,
    Batch,
    BatchStudent,
    FeePlan,
    Installment,
    InstituteSetting,
    Payment,
    PaymentAdjustment,
    PaymentAdjustmentAllocation,
    PaymentAllocation,
    Receipt,
    Role,
    StudentProfile,
    User,
)
from app.schemas.finance import (
    AdjustmentAllocationInput,
    FeePlanCreate,
    FeePlanRead,
    FinanceReportSummary,
    InstallmentRead,
    PaymentAdjustmentCreate,
    PaymentAdjustmentRead,
    PaymentAllocationRead,
    PaymentCreate,
    PaymentMethodTotal,
    PaymentRead,
    ReceiptRead,
    StudentFeeSummary,
    quantize_money,
)
from app.schemas.student import PaginatedResponse
from app.services.payment_provider import get_payment_provider
from app.services.receipt_renderer import ReceiptDocumentData, render_receipt_pdf
from app.services.code_generator import next_code
from app.services.collection_totals import collection_totals

ZERO = Decimal("0.00")


def _audit(
    db: Session,
    actor: User,
    action: str,
    entity_type: str,
    entity_id: UUID | None,
    summary: str,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            summary=summary[:240],
        )
    )


def _next_number(db: Session, prefix: str, year: int) -> str:
    columns = {
        "PAY": Payment.payment_number,
        "REC": Receipt.receipt_number,
        "ADJ": PaymentAdjustment.adjustment_number,
    }
    return next_code(db, prefix, year, columns[prefix])


def _total_pages(total: int, page_size: int) -> int:
    return max(1, math.ceil(total / page_size)) if total > 0 else 1


def _as_utc(value: date, *, end: bool = False) -> datetime:
    boundary = value + timedelta(days=1) if end else value
    return datetime.combine(boundary, time.min, tzinfo=UTC)


def _payment_fingerprint(body: PaymentCreate) -> str:
    canonical = {
        "enrolment_id": str(body.enrolment_id),
        "amount": f"{body.amount:.2f}",
        "payment_method": body.payment_method,
        "reference_number": body.reference_number,
        "allocations": sorted(
            [
                {"installment_id": str(a.installment_id), "amount": f"{a.amount:.2f}"}
                for a in body.allocations
            ],
            key=lambda x: x["installment_id"],
        ),
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _installment_ledger(
    db: Session, installment_ids: list[UUID]
) -> dict[UUID, tuple[Decimal, Decimal]]:
    """Return {installment_id: (allocated, reversed)} using SQL SUM -> Decimal."""
    if not installment_ids:
        return {}
    alloc_rows = db.execute(
        select(PaymentAllocation.installment_id, func.coalesce(func.sum(PaymentAllocation.amount), 0))
        .where(PaymentAllocation.installment_id.in_(installment_ids))
        .group_by(PaymentAllocation.installment_id)
    ).all()
    rev_rows = db.execute(
        select(
            PaymentAdjustmentAllocation.installment_id,
            func.coalesce(func.sum(PaymentAdjustmentAllocation.amount), 0),
        )
        .where(PaymentAdjustmentAllocation.installment_id.in_(installment_ids))
        .group_by(PaymentAdjustmentAllocation.installment_id)
    ).all()
    alloc_map = {iid: quantize_money(Decimal(str(val))) for iid, val in alloc_rows}
    rev_map = {iid: quantize_money(Decimal(str(val))) for iid, val in rev_rows}
    return {
        iid: (alloc_map.get(iid, ZERO), rev_map.get(iid, ZERO))
        for iid in installment_ids
    }


def _recompute_installment_and_plan_statuses(db: Session, fee_plan: FeePlan) -> Decimal:
    """Refresh derived status flags on installments/plan from ledger; return outstanding balance."""
    installments = list(
        db.scalars(
            select(Installment)
            .where(Installment.fee_plan_id == fee_plan.id)
            .order_by(Installment.sequence)
        )
    )
    ledger = _installment_ledger(db, [i.id for i in installments])
    total_net_applied = ZERO
    for inst in installments:
        allocated, reversed_amt = ledger.get(inst.id, (ZERO, ZERO))
        net_paid = quantize_money(allocated - reversed_amt)
        total_net_applied += net_paid
        if inst.status != "waived":
            if net_paid <= ZERO:
                inst.status = "pending"
            elif net_paid >= inst.amount:
                inst.status = "paid"
            else:
                inst.status = "partial"

    net_payable = quantize_money(
        fee_plan.course_fee + fee_plan.admission_fee - fee_plan.discount_amount
    )
    outstanding = quantize_money(net_payable - total_net_applied)
    if fee_plan.status != "cancelled":
        fee_plan.status = "settled" if outstanding <= ZERO else "active"
    return outstanding


def _build_fee_plan_read(db: Session, plan: FeePlan) -> FeePlanRead:
    today = datetime.now(UTC).date()
    installments = list(plan.installments)
    ledger = _installment_ledger(db, [i.id for i in installments])

    inst_reads: list[InstallmentRead] = []
    for inst in installments:
        allocated, reversed_amt = ledger.get(inst.id, (ZERO, ZERO))
        net_paid = quantize_money(allocated - reversed_amt)
        remaining = max(ZERO, quantize_money(inst.amount - net_paid))
        is_overdue = remaining > ZERO and inst.status != "waived" and inst.due_date < today
        inst_reads.append(
            InstallmentRead(
                id=inst.id,
                fee_plan_id=inst.fee_plan_id,
                sequence=inst.sequence,
                label=inst.label,
                due_date=inst.due_date,
                amount=quantize_money(inst.amount),
                allocated_amount=allocated,
                reversed_amount=reversed_amt,
                net_paid_amount=net_paid,
                remaining_amount=remaining,
                status=inst.status,  # type: ignore[arg-type]
                is_overdue=is_overdue,
            )
        )

    total_paid_raw = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.enrolment_id == plan.enrolment_id
        )
    )
    total_adj_raw = db.scalar(
        select(func.coalesce(func.sum(PaymentAdjustment.amount), 0))
        .join(Payment, Payment.id == PaymentAdjustment.original_payment_id)
        .where(Payment.enrolment_id == plan.enrolment_id)
    )
    total_paid = quantize_money(Decimal(str(total_paid_raw or 0)))
    total_adjusted = quantize_money(Decimal(str(total_adj_raw or 0)))
    net_collected = quantize_money(total_paid - total_adjusted)
    gross = quantize_money(plan.course_fee + plan.admission_fee)
    net_payable = quantize_money(gross - plan.discount_amount)
    outstanding = quantize_money(net_payable - net_collected)

    enrol = plan.enrolment
    return FeePlanRead(
        id=plan.id,
        enrolment_id=plan.enrolment_id,
        student_id=enrol.student_id,
        student_name=enrol.student.full_name,
        admission_number=enrol.student.admission_number,
        batch_code=enrol.batch.code,
        batch_name=enrol.batch.name,
        course_title=enrol.batch.course.title,
        course_fee=quantize_money(plan.course_fee),
        admission_fee=quantize_money(plan.admission_fee),
        gross_fee=gross,
        discount_amount=quantize_money(plan.discount_amount),
        discount_reason=plan.discount_reason,
        discount_approved_by_id=plan.discount_approved_by_id,
        discount_approved_at=plan.discount_approved_at,
        net_payable=net_payable,
        total_paid=total_paid,
        total_adjusted=total_adjusted,
        net_collected=net_collected,
        outstanding_balance=outstanding,
        currency=plan.currency,
        plan_type=plan.plan_type,  # type: ignore[arg-type]
        status=plan.status,  # type: ignore[arg-type]
        notes=plan.notes,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        installments=inst_reads,
    )


def _build_receipt_read(payment: Payment) -> ReceiptRead | None:
    r = payment.receipt
    if r is None:
        return None
    return ReceiptRead(
        id=r.id,
        receipt_number=r.receipt_number,
        payment_id=payment.id,
        payment_number=payment.payment_number,
        student_name=payment.student.full_name,
        admission_number=payment.student.admission_number,
        course_title=payment.enrolment.batch.course.title,
        batch_code=payment.enrolment.batch.code,
        amount=quantize_money(payment.amount),
        payment_method=payment.payment_method,  # type: ignore[arg-type]
        reference_number=payment.reference_number,
        balance_after_payment=quantize_money(r.balance_after_payment),
        currency=r.currency,
        issued_at=r.issued_at,
        has_pdf=bool(r.pdf_storage_path),
    )


def _build_payment_read(
    payment: Payment, *, idempotent_replay: bool = False
) -> PaymentRead:
    adjustments = [
        PaymentAdjustmentRead(
            id=adj.id,
            adjustment_number=adj.adjustment_number,
            original_payment_id=adj.original_payment_id,
            adjustment_type=adj.adjustment_type,  # type: ignore[arg-type]
            amount=quantize_money(adj.amount),
            currency=adj.currency,
            reason=adj.reason,
            reference_number=adj.reference_number,
            occurred_at=adj.occurred_at,
            allocations=[
                AdjustmentAllocationInput(
                    installment_id=aa.installment_id,
                    amount=quantize_money(aa.amount),
                )
                for aa in adj.allocations
            ],
        )
        for adj in payment.adjustments
    ]
    total_adj = sum((a.amount for a in adjustments), ZERO)
    return PaymentRead(
        id=payment.id,
        payment_number=payment.payment_number,
        enrolment_id=payment.enrolment_id,
        student_id=payment.student_id,
        student_name=payment.student.full_name,
        admission_number=payment.student.admission_number,
        batch_code=payment.enrolment.batch.code,
        course_title=payment.enrolment.batch.course.title,
        amount=quantize_money(payment.amount),
        adjusted_amount=quantize_money(total_adj),
        net_amount=quantize_money(payment.amount - total_adj),
        currency=payment.currency,
        payment_method=payment.payment_method,  # type: ignore[arg-type]
        reference_number=payment.reference_number,
        provider=payment.provider,
        paid_at=payment.paid_at,
        status="posted",
        notes=payment.notes,
        allocations=[
            PaymentAllocationRead(
                id=a.id,
                installment_id=a.installment_id,
                installment_sequence=a.installment.sequence,
                installment_label=a.installment.label,
                amount=quantize_money(a.amount),
            )
            for a in payment.allocations
        ],
        adjustments=adjustments,
        receipt=_build_receipt_read(payment),
        idempotent_replay=idempotent_replay,
    )


def _ensure_student_owns(db: Session, actor: User, student_id: UUID) -> None:
    if Role(actor.role) is Role.STUDENT:
        profile = db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == actor.id)
        )
        if profile is None or profile.id != student_id:
            raise HTTPException(
                status_code=403,
                detail="You can only view your own financial records.",
            )


def _load_plan(db: Session, fee_plan_id: UUID) -> FeePlan:
    plan = db.scalar(
        select(FeePlan)
        .options(
            selectinload(FeePlan.installments),
            selectinload(FeePlan.enrolment).selectinload(BatchStudent.student),
            selectinload(FeePlan.enrolment)
            .selectinload(BatchStudent.batch)
            .selectinload(Batch.course),
        )
        .where(FeePlan.id == fee_plan_id)
    )
    if plan is None:
        raise HTTPException(status_code=404, detail="Fee plan not found.")
    return plan


def _load_payment(db: Session, payment_id: UUID) -> Payment:
    payment = db.scalar(
        select(Payment)
        .options(
            selectinload(Payment.student),
            selectinload(Payment.enrolment)
            .selectinload(BatchStudent.batch)
            .selectinload(Batch.course),
            selectinload(Payment.allocations).selectinload(PaymentAllocation.installment),
            selectinload(Payment.adjustments).selectinload(PaymentAdjustment.allocations),
            selectinload(Payment.receipt),
        )
        .where(Payment.id == payment_id)
    )
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found.")
    return payment


def _split_evenly(total: Decimal, count: int) -> list[Decimal]:
    """Split Decimal amount into `count` exact 2-dp parts summing strictly to `total`."""
    cents = int((total * 100).to_integral_value())
    base, rem = divmod(cents, count)
    return [
        (Decimal(base + (1 if idx < rem else 0)) / Decimal("100")).quantize(
            Decimal("0.01")
        )
        for idx in range(count)
    ]


class FinanceService:
    @staticmethod
    def create_fee_plan(
        db: Session, body: FeePlanCreate, actor: User
    ) -> FeePlanRead:
        enrolment = db.scalar(
            select(BatchStudent)
            .options(
                selectinload(BatchStudent.student),
                selectinload(BatchStudent.batch).selectinload(Batch.course),
            )
            .where(BatchStudent.id == body.enrolment_id)
        )
        if enrolment is None:
            raise HTTPException(status_code=404, detail="Enrolment not found.")
        if db.scalar(select(FeePlan.id).where(FeePlan.enrolment_id == enrolment.id)):
            raise HTTPException(
                status_code=409,
                detail="A fee plan already exists for this enrolment.",
            )

        gross = quantize_money(body.course_fee + body.admission_fee)
        net_payable = quantize_money(gross - body.discount_amount)
        now = datetime.now(UTC)
        first_due = body.first_due_date or now.date()

        schedule: list[tuple[int, str, date, Decimal]] = []
        if net_payable > ZERO:
            if body.installments:
                seqs: set[int] = set()
                sched_total = ZERO
                for idx, item in enumerate(body.installments, start=1):
                    seq = item.sequence or idx
                    if seq in seqs:
                        raise HTTPException(
                            status_code=422,
                            detail=f"Duplicate installment sequence: {seq}.",
                        )
                    seqs.add(seq)
                    sched_total += item.amount
                    schedule.append(
                        (seq, item.label or f"Installment {seq}", item.due_date, item.amount)
                    )
                if quantize_money(sched_total) != net_payable:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Installment schedule total ({quantize_money(sched_total)}) must equal net payable ({net_payable}).",
                    )
            elif body.plan_type == "full":
                schedule.append((1, "Full Payment", first_due, net_payable))
            else:
                count = body.installment_count or 1
                if count > int((net_payable * 100)):
                    raise HTTPException(
                        status_code=422,
                        detail="Installment count exceeds payable amount in smallest currency unit.",
                    )
                parts = _split_evenly(net_payable, count)
                for idx, part in enumerate(parts, start=1):
                    due = first_due + timedelta(days=body.interval_days * (idx - 1))
                    schedule.append((idx, f"Installment {idx}", due, part))

        plan = FeePlan(
            enrolment_id=enrolment.id,
            course_fee=body.course_fee,
            admission_fee=body.admission_fee,
            discount_amount=body.discount_amount,
            discount_reason=body.discount_reason,
            discount_approved_by_id=actor.id if body.discount_amount > ZERO else None,
            discount_approved_at=now if body.discount_amount > ZERO else None,
            currency=body.currency,
            plan_type=body.plan_type,
            status="settled" if net_payable == ZERO else "active",
            notes=body.notes,
            created_by_id=actor.id,
        )
        db.add(plan)
        try:
            db.flush()
            for seq, label, due, amount in schedule:
                db.add(
                    Installment(
                        fee_plan_id=plan.id,
                        sequence=seq,
                        label=label,
                        due_date=due,
                        amount=amount,
                        status="pending",
                    )
                )
            _audit(
                db,
                actor,
                "fee_plan.created",
                "fee_plan",
                plan.id,
                f"Fee plan created for {enrolment.student.admission_number} ({enrolment.batch.code}): net {plan.currency} {net_payable:.2f}",
            )
            if body.discount_amount > ZERO:
                _audit(
                    db,
                    actor,
                    "fee_plan.discount_applied",
                    "fee_plan",
                    plan.id,
                    f"Discount {plan.currency} {body.discount_amount:.2f}: {body.discount_reason}",
                )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Fee plan could not be created due to a conflicting record.",
            ) from exc
        return _build_fee_plan_read(db, _load_plan(db, plan.id))

    @staticmethod
    def list_fee_plans(
        db: Session,
        actor: User,
        *,
        student_id: UUID | None = None,
        enrolment_id: UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[FeePlanRead]:
        query = (
            select(FeePlan)
            .join(BatchStudent, BatchStudent.id == FeePlan.enrolment_id)
            .options(
                selectinload(FeePlan.installments),
                selectinload(FeePlan.enrolment).selectinload(BatchStudent.student),
                selectinload(FeePlan.enrolment)
                .selectinload(BatchStudent.batch)
                .selectinload(Batch.course),
            )
        )
        count_query = select(func.count(FeePlan.id)).join(
            BatchStudent, BatchStudent.id == FeePlan.enrolment_id
        )
        filters = []
        if Role(actor.role) is Role.STUDENT:
            profile = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if profile is None:
                return PaginatedResponse(
                    items=[], total=0, page=page, page_size=page_size, total_pages=1
                )
            filters.append(BatchStudent.student_id == profile.id)
        if student_id is not None:
            _ensure_student_owns(db, actor, student_id)
            filters.append(BatchStudent.student_id == student_id)
        if enrolment_id is not None:
            filters.append(FeePlan.enrolment_id == enrolment_id)
        if status:
            filters.append(FeePlan.status == status)
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = db.scalar(count_query) or 0
        plans = list(
            db.scalars(
                query.order_by(FeePlan.created_at.desc(), FeePlan.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[_build_fee_plan_read(db, p) for p in plans],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_fee_plan(db: Session, fee_plan_id: UUID, actor: User) -> FeePlanRead:
        plan = _load_plan(db, fee_plan_id)
        _ensure_student_owns(db, actor, plan.enrolment.student_id)
        return _build_fee_plan_read(db, plan)

    @staticmethod
    def post_payment(
        db: Session,
        body: PaymentCreate,
        actor: User,
        *,
        header_idempotency_key: str | None = None,
    ) -> PaymentRead:
        idem_key = (header_idempotency_key or body.idempotency_key or "").strip() or None
        fingerprint = _payment_fingerprint(body)

        if idem_key is not None:
            existing = db.scalar(
                select(Payment).where(Payment.idempotency_key == idem_key)
            )
            if existing is not None:
                if existing.request_fingerprint != fingerprint:
                    raise HTTPException(
                        status_code=409,
                        detail="Idempotency key was already used with a different payment payload.",
                    )
                return _build_payment_read(
                    _load_payment(db, existing.id), idempotent_replay=True
                )

        enrolment = db.scalar(
            select(BatchStudent)
            .options(
                selectinload(BatchStudent.student),
                selectinload(BatchStudent.batch).selectinload(Batch.course),
            )
            .where(BatchStudent.id == body.enrolment_id)
        )
        if enrolment is None:
            raise HTTPException(status_code=404, detail="Enrolment not found.")

        plan = db.scalar(
            select(FeePlan)
            .where(FeePlan.enrolment_id == enrolment.id)
            .with_for_update()
        )
        if plan is None:
            raise HTTPException(
                status_code=404,
                detail="No fee plan exists for this enrolment. Create a fee plan first.",
            )
        if plan.status == "cancelled":
            raise HTTPException(
                status_code=409,
                detail="Cannot post a payment against a cancelled fee plan.",
            )

        inst_ids = [a.installment_id for a in body.allocations]
        installments = {
            inst.id: inst
            for inst in db.scalars(
                select(Installment)
                .where(Installment.id.in_(inst_ids))
                .with_for_update()
            ).all()
        }
        if len(installments) != len(inst_ids):
            raise HTTPException(
                status_code=404, detail="One or more installments were not found."
            )
        for inst in installments.values():
            if inst.fee_plan_id != plan.id:
                raise HTTPException(
                    status_code=422,
                    detail="All allocated installments must belong to the same enrolment fee plan.",
                )
            if inst.status == "waived":
                raise HTTPException(
                    status_code=409,
                    detail=f"Installment #{inst.sequence} is waived and cannot accept payments.",
                )

        ledger = _installment_ledger(db, inst_ids)
        for alloc in body.allocations:
            inst = installments[alloc.installment_id]
            allocated, reversed_amt = ledger.get(inst.id, (ZERO, ZERO))
            remaining = quantize_money(inst.amount - (allocated - reversed_amt))
            if alloc.amount > remaining:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Over-allocation blocked for installment #{inst.sequence}: "
                        f"attempting {plan.currency} {alloc.amount:.2f} but only "
                        f"{plan.currency} {remaining:.2f} remains due."
                    ),
                )

        provider = get_payment_provider()
        auth_result = provider.record(
            amount=body.amount,
            currency=plan.currency,
            payment_method=body.payment_method,
            reference_number=body.reference_number,
        )
        if not auth_result.accepted:
            raise HTTPException(
                status_code=402, detail="Payment provider rejected the transaction."
            )

        now = datetime.now(UTC)
        paid_at = body.paid_at or now
        if paid_at.tzinfo is None:
            paid_at = paid_at.replace(tzinfo=UTC)

        try:
            payment_number = _next_number(db, "PAY", paid_at.year)
            payment = Payment(
                payment_number=payment_number,
                enrolment_id=enrolment.id,
                student_id=enrolment.student_id,
                amount=body.amount,
                currency=plan.currency,
                payment_method=body.payment_method,
                reference_number=auth_result.provider_reference,
                provider=auth_result.provider_name,
                paid_at=paid_at,
                status="posted",
                idempotency_key=idem_key,
                request_fingerprint=fingerprint,
                notes=body.notes,
                recorded_by_id=actor.id,
            )
            db.add(payment)
            db.flush()

            allocation_lines: list[str] = []
            for alloc in body.allocations:
                inst = installments[alloc.installment_id]
                db.add(
                    PaymentAllocation(
                        payment_id=payment.id,
                        installment_id=inst.id,
                        amount=alloc.amount,
                    )
                )
                label = inst.label or f"Installment {inst.sequence}"
                allocation_lines.append(
                    f"{label} (#{inst.sequence}): {plan.currency} {alloc.amount:.2f}"
                )
            db.flush()

            balance_after = _recompute_installment_and_plan_statuses(db, plan)
            receipt_number = _next_number(db, "REC", paid_at.year)
            institute = db.get(InstituteSetting, 1)
            pdf_path = render_receipt_pdf(
                ReceiptDocumentData(
                    institute_name=(
                        institute.name if institute else settings.institute_name
                    ),
                    institute_address=(
                        institute.address if institute else settings.institute_address
                    ),
                    institute_phone=(
                        institute.phone if institute else settings.institute_phone
                    ),
                    institute_email=(
                        institute.email if institute else settings.institute_email
                    ),
                    receipt_number=receipt_number,
                    payment_number=payment_number,
                    issued_at=now,
                    student_name=enrolment.student.full_name,
                    admission_number=enrolment.student.admission_number,
                    course_title=enrolment.batch.course.title,
                    batch_code=enrolment.batch.code,
                    payment_method=body.payment_method,
                    reference_number=auth_result.provider_reference,
                    currency=plan.currency,
                    amount_paid=body.amount,
                    balance_after_payment=balance_after,
                    allocation_lines=tuple(allocation_lines),
                )
            )
            db.add(
                Receipt(
                    receipt_number=receipt_number,
                    payment_id=payment.id,
                    issued_at=now,
                    balance_after_payment=balance_after,
                    currency=plan.currency,
                    pdf_storage_path=pdf_path,
                    issued_by_id=actor.id,
                )
            )
            _audit(
                db,
                actor,
                "payment.posted",
                "payment",
                payment.id,
                f"Payment {payment_number} posted for {enrolment.student.admission_number}: {plan.currency} {body.amount:.2f} ({body.payment_method})",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Duplicate payment or conflicting idempotency key detected.",
            ) from exc

        return _build_payment_read(_load_payment(db, payment.id))

    @staticmethod
    def post_adjustment(
        db: Session,
        payment_id: UUID,
        body: PaymentAdjustmentCreate,
        actor: User,
        *,
        header_idempotency_key: str | None = None,
    ) -> PaymentRead:
        idem_key = (header_idempotency_key or body.idempotency_key or "").strip() or None
        if idem_key is not None:
            existing = db.scalar(
                select(PaymentAdjustment).where(
                    PaymentAdjustment.idempotency_key == idem_key
                )
            )
            if existing is not None:
                return _build_payment_read(
                    _load_payment(db, existing.original_payment_id),
                    idempotent_replay=True,
                )

        payment = db.scalar(
            select(Payment)
            .options(selectinload(Payment.allocations))
            .where(Payment.id == payment_id)
            .with_for_update()
        )
        if payment is None:
            raise HTTPException(status_code=404, detail="Original payment not found.")

        prior_adj_raw = db.scalar(
            select(func.coalesce(func.sum(PaymentAdjustment.amount), 0)).where(
                PaymentAdjustment.original_payment_id == payment.id
            )
        )
        prior_adj = quantize_money(Decimal(str(prior_adj_raw or 0)))
        refundable = quantize_money(payment.amount - prior_adj)
        if body.amount > refundable:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Adjustment exceeds remaining reversible amount: "
                    f"attempting {payment.currency} {body.amount:.2f}, available {payment.currency} {refundable:.2f}."
                ),
            )

        orig_alloc_map = {
            a.installment_id: quantize_money(a.amount) for a in payment.allocations
        }
        prior_inst_adj_rows = db.execute(
            select(
                PaymentAdjustmentAllocation.installment_id,
                func.coalesce(func.sum(PaymentAdjustmentAllocation.amount), 0),
            )
            .join(
                PaymentAdjustment,
                PaymentAdjustment.id == PaymentAdjustmentAllocation.adjustment_id,
            )
            .where(PaymentAdjustment.original_payment_id == payment.id)
            .group_by(PaymentAdjustmentAllocation.installment_id)
        ).all()
        prior_inst_adj = {
            iid: quantize_money(Decimal(str(val))) for iid, val in prior_inst_adj_rows
        }

        for aa in body.allocations:
            if aa.installment_id not in orig_alloc_map:
                raise HTTPException(
                    status_code=422,
                    detail="Adjustment must target installments allocated on the original payment.",
                )
            available_on_inst = quantize_money(
                orig_alloc_map[aa.installment_id]
                - prior_inst_adj.get(aa.installment_id, ZERO)
            )
            if aa.amount > available_on_inst:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Adjustment allocation ({aa.amount:.2f}) exceeds remaining allocated amount "
                        f"({available_on_inst:.2f}) on that installment."
                    ),
                )

        now = datetime.now(UTC)
        adj_number = _next_number(db, "ADJ", now.year)
        adjustment = PaymentAdjustment(
            adjustment_number=adj_number,
            original_payment_id=payment.id,
            adjustment_type=body.adjustment_type,
            amount=body.amount,
            currency=payment.currency,
            reason=body.reason,
            reference_number=body.reference_number,
            idempotency_key=idem_key,
            created_by_id=actor.id,
            occurred_at=now,
        )
        db.add(adjustment)
        db.flush()
        for aa in body.allocations:
            db.add(
                PaymentAdjustmentAllocation(
                    adjustment_id=adjustment.id,
                    installment_id=aa.installment_id,
                    amount=aa.amount,
                )
            )
        db.flush()

        plan = db.scalar(
            select(FeePlan)
            .where(FeePlan.enrolment_id == payment.enrolment_id)
            .with_for_update()
        )
        if plan is not None:
            _recompute_installment_and_plan_statuses(db, plan)

        _audit(
            db,
            actor,
            f"payment.{body.adjustment_type}",
            "payment",
            payment.id,
            f"{adj_number} ({body.adjustment_type}) {payment.currency} {body.amount:.2f} on {payment.payment_number}: {body.reason}",
        )
        db.commit()
        return _build_payment_read(_load_payment(db, payment.id))

    @staticmethod
    def list_payments(
        db: Session,
        actor: User,
        *,
        student_id: UUID | None = None,
        enrolment_id: UUID | None = None,
        payment_method: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[PaymentRead]:
        query = select(Payment).options(
            selectinload(Payment.student),
            selectinload(Payment.enrolment)
            .selectinload(BatchStudent.batch)
            .selectinload(Batch.course),
            selectinload(Payment.allocations).selectinload(PaymentAllocation.installment),
            selectinload(Payment.adjustments).selectinload(PaymentAdjustment.allocations),
            selectinload(Payment.receipt),
        )
        count_query = select(func.count(Payment.id))
        filters = []
        if Role(actor.role) is Role.STUDENT:
            profile = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if profile is None:
                return PaginatedResponse(
                    items=[], total=0, page=page, page_size=page_size, total_pages=1
                )
            filters.append(Payment.student_id == profile.id)
        if student_id is not None:
            _ensure_student_owns(db, actor, student_id)
            filters.append(Payment.student_id == student_id)
        if enrolment_id is not None:
            filters.append(Payment.enrolment_id == enrolment_id)
        if payment_method:
            filters.append(Payment.payment_method == payment_method)
        if date_from is not None:
            filters.append(Payment.paid_at >= _as_utc(date_from))
        if date_to is not None:
            filters.append(Payment.paid_at < _as_utc(date_to, end=True))
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = db.scalar(count_query) or 0
        payments = list(
            db.scalars(
                query.order_by(Payment.paid_at.desc(), Payment.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[_build_payment_read(p) for p in payments],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_payment(db: Session, payment_id: UUID, actor: User) -> PaymentRead:
        payment = _load_payment(db, payment_id)
        _ensure_student_owns(db, actor, payment.student_id)
        return _build_payment_read(payment)

    @staticmethod
    def get_receipt(
        db: Session, receipt_id: UUID, actor: User
    ) -> tuple[Receipt, Payment]:
        receipt = db.get(Receipt, receipt_id)
        if receipt is None:
            raise HTTPException(status_code=404, detail="Receipt not found.")
        payment = _load_payment(db, receipt.payment_id)
        _ensure_student_owns(db, actor, payment.student_id)
        return receipt, payment

    @staticmethod
    def get_student_fee_summary(
        db: Session, student_id: UUID, actor: User
    ) -> StudentFeeSummary:
        _ensure_student_owns(db, actor, student_id)
        student = db.get(StudentProfile, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        plans = list(
            db.scalars(
                select(FeePlan)
                .join(BatchStudent, BatchStudent.id == FeePlan.enrolment_id)
                .options(
                    selectinload(FeePlan.installments),
                    selectinload(FeePlan.enrolment).selectinload(BatchStudent.student),
                    selectinload(FeePlan.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course),
                )
                .where(BatchStudent.student_id == student_id)
                .order_by(FeePlan.created_at.desc())
            )
        )
        plan_reads = [_build_fee_plan_read(db, p) for p in plans]
        payments = list(
            db.scalars(
                select(Payment)
                .options(
                    selectinload(Payment.student),
                    selectinload(Payment.enrolment)
                    .selectinload(BatchStudent.batch)
                    .selectinload(Batch.course),
                    selectinload(Payment.allocations).selectinload(
                        PaymentAllocation.installment
                    ),
                    selectinload(Payment.adjustments).selectinload(
                        PaymentAdjustment.allocations
                    ),
                    selectinload(Payment.receipt),
                )
                .where(Payment.student_id == student_id)
                .order_by(Payment.paid_at.desc())
            )
        )
        total_gross = sum((p.gross_fee for p in plan_reads), ZERO)
        total_disc = sum((p.discount_amount for p in plan_reads), ZERO)
        total_net = sum((p.net_payable for p in plan_reads), ZERO)
        total_paid = sum((p.total_paid for p in plan_reads), ZERO)
        total_adj = sum((p.total_adjusted for p in plan_reads), ZERO)
        total_collected = quantize_money(total_paid - total_adj)
        total_out = quantize_money(total_net - total_collected)

        return StudentFeeSummary(
            student_id=student.id,
            admission_number=student.admission_number,
            full_name=student.full_name,
            currency=settings.default_currency,
            total_gross_fee=quantize_money(total_gross),
            total_discount=quantize_money(total_disc),
            total_net_payable=quantize_money(total_net),
            total_paid=quantize_money(total_paid),
            total_adjusted=quantize_money(total_adj),
            total_net_collected=total_collected,
            total_outstanding=total_out,
            fee_plans=plan_reads,
            payments=[_build_payment_read(p) for p in payments],
        )

    @staticmethod
    def get_my_fee_summary(db: Session, actor: User) -> StudentFeeSummary:
        student = db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == actor.id)
        )
        if student is None:
            raise HTTPException(
                status_code=404, detail="No student profile is linked to this account."
            )
        return FinanceService.get_student_fee_summary(db, student.id, actor)

    @staticmethod
    def get_report_summary(
        db: Session, date_from: date, date_to: date
    ) -> FinanceReportSummary:
        if date_from > date_to:
            raise HTTPException(
                status_code=422, detail="date_from must be on or before date_to."
            )
        if (date_to - date_from).days > 366:
            raise HTTPException(
                status_code=422, detail="Date range cannot exceed 366 days."
            )
        start = _as_utc(date_from)
        end = _as_utc(date_to, end=True)

        gross, adj, net = collection_totals(db, start, end)
        pay_count = db.scalar(
            select(func.count(Payment.id)).where(
                Payment.paid_at >= start,
                Payment.paid_at < end,
            )
        )
        adj_count = db.scalar(
            select(func.count(PaymentAdjustment.id)).where(
                PaymentAdjustment.occurred_at >= start,
                PaymentAdjustment.occurred_at < end,
            )
        )

        method_rows = db.execute(
            select(
                Payment.payment_method,
                func.count(Payment.id),
                func.coalesce(func.sum(Payment.amount), 0),
            )
            .where(Payment.paid_at >= start, Payment.paid_at < end)
            .group_by(Payment.payment_method)
        ).all()

        # Global reconciled outstanding across all active/settled fee plans
        all_plans = list(
            db.scalars(
                select(FeePlan)
                .where(FeePlan.status != "cancelled")
                .options(selectinload(FeePlan.installments))
            )
        )
        total_net_payable = sum(
            (p.course_fee + p.admission_fee - p.discount_amount for p in all_plans),
            ZERO,
        )
        all_paid_raw = db.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0))
            .join(FeePlan, FeePlan.enrolment_id == Payment.enrolment_id)
            .where(FeePlan.status != "cancelled")
        )
        all_adj_raw = db.scalar(
            select(func.coalesce(func.sum(PaymentAdjustment.amount), 0))
            .join(Payment, Payment.id == PaymentAdjustment.original_payment_id)
            .join(FeePlan, FeePlan.enrolment_id == Payment.enrolment_id)
            .where(FeePlan.status != "cancelled")
        )
        outstanding_all = quantize_money(
            total_net_payable
            - Decimal(str(all_paid_raw or 0))
            + Decimal(str(all_adj_raw or 0))
        )

        today = datetime.now(UTC).date()
        all_inst = [
            inst
            for plan in all_plans
            for inst in plan.installments
            if inst.due_date < today and inst.status != "waived"
        ]
        inst_ledger = _installment_ledger(db, [i.id for i in all_inst])
        overdue_total = ZERO
        overdue_count = 0
        for inst in all_inst:
            allocated, rev = inst_ledger.get(inst.id, (ZERO, ZERO))
            rem = quantize_money(inst.amount - (allocated - rev))
            if rem > ZERO:
                overdue_total += rem
                overdue_count += 1

        return FinanceReportSummary(
            date_from=date_from,
            date_to=date_to,
            currency=settings.default_currency,
            gross_collections=gross,
            total_adjustments=adj,
            net_collections=net,
            payment_count=int(pay_count or 0),
            adjustment_count=int(adj_count or 0),
            total_outstanding_all_plans=outstanding_all,
            total_overdue_installments_amount=quantize_money(overdue_total),
            overdue_installment_count=overdue_count,
            by_method=[
                PaymentMethodTotal(
                    payment_method=m,  # type: ignore[arg-type]
                    count=int(c),
                    total_amount=quantize_money(Decimal(str(t))),
                )
                for m, c, t in method_rows
            ],
        )
