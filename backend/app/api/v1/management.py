"""Role-scoped management dashboard, institute settings, and audit endpoints."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import DbSession, get_current_user, require_roles
from app.core.config import settings
from app.models.attendance import AttendanceRecord, AttendanceSession
from app.models.finance import Payment
from app.models.public import AuditLog, Certificate, Course, Enquiry, InstituteSetting
from app.models.student import Batch, BatchStudent, StudentProfile, TeacherProfile
from app.models.user import Role, User
from app.schemas.management import (
    AuditLogRead,
    CategoryBreakdownItem,
    DashboardActivity,
    DashboardAnalytics,
    DashboardKpiCard,
    DashboardMetric,
    DashboardPeriod,
    DashboardSummary,
    InstituteSettingsRead,
    InstituteSettingsUpdate,
    TopCourseItem,
    TrendPoint,
)
from app.services.collection_totals import collection_totals

router = APIRouter(tags=["management"])
AdminUser = Annotated[
    User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN))
]
SuperAdmin = Annotated[User, Depends(require_roles(Role.SUPER_ADMIN))]


def _date_window(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    today = datetime.now(UTC).date()
    start = date_from or today.replace(day=1)
    end = date_to or today
    if start > end:
        raise HTTPException(
            status_code=422, detail="date_from must be on or before date_to."
        )
    if (end - start).days > 366:
        raise HTTPException(
            status_code=422, detail="Date range cannot exceed 366 days."
        )
    return start, end


def _as_utc(value: date, *, end: bool = False) -> datetime:
    boundary = value + timedelta(days=1) if end else value
    return datetime.combine(boundary, time.min, tzinfo=UTC)


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _resolve_period(
    period: DashboardPeriod,
    date_from: date | None,
    date_to: date | None,
) -> tuple[date, date, date, date]:
    if date_from is not None or date_to is not None:
        start, end = _date_window(date_from, date_to)
        span = (end - start).days + 1
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span - 1)
        return start, end, prev_start, prev_end

    today = datetime.now(UTC).date()
    if period == "this_month":
        start = today.replace(day=1)
        end = today
        prev_end = start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
    elif period == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        start = end.replace(day=1)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
    elif period == "last_90_days":
        end = today
        start = today - timedelta(days=89)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=89)
    else:  # this_year
        end = today
        start = today.replace(month=1, day=1)
        prev_start = start.replace(year=start.year - 1)
        try:
            prev_end = end.replace(year=end.year - 1)
        except ValueError:
            prev_end = date(end.year - 1, 2, 28)
    return start, end, prev_start, prev_end


def _split_buckets(
    start: date, end: date, count: int = 4
) -> list[tuple[date, date]]:
    total_days = max(1, (end - start).days + 1)
    if total_days <= count:
        return [
            (
                start + timedelta(days=min(idx, total_days - 1)),
                start + timedelta(days=min(idx, total_days - 1)),
            )
            for idx in range(count)
        ]
    buckets: list[tuple[date, date]] = []
    base = total_days // count
    remainder = total_days % count
    cursor = start
    for idx in range(count):
        size = base + (1 if idx < remainder else 0)
        b_end = cursor + timedelta(days=size - 1)
        buckets.append((cursor, b_end))
        cursor = b_end + timedelta(days=1)
    return buckets


def _delta_percent(current: Decimal | int, previous: Decimal | int) -> float | None:
    cur = Decimal(current)
    prev = Decimal(previous)
    if prev == 0:
        return 0.0 if cur == 0 else None
    return round(float((cur - prev) / prev * Decimal("100")), 1)


def _format_inr(amount: Decimal) -> str:
    quantized = amount.quantize(Decimal("0.01"))
    whole_str, frac_str = f"{abs(quantized):.2f}".split(".")
    if len(whole_str) > 3:
        head, tail = whole_str[:-3], whole_str[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.append(head[-2:])
            head = head[:-2]
        if head:
            groups.append(head)
        whole_fmt = ",".join(reversed(groups)) + "," + tail
    else:
        whole_fmt = whole_str
    sign = "-" if quantized < 0 else ""
    if frac_str == "00":
        return f"{sign}₹{whole_fmt}"
    return f"{sign}₹{whole_fmt}.{frac_str}"


def _bucket_counts(
    db: Session,
    column,  # type: ignore[no-untyped-def]
    buckets: list[tuple[date, date]],
    *extra_filters,
) -> list[float]:
    values: list[float] = []
    seen_ranges: set[tuple[date, date]] = set()
    for b_start, b_end in buckets:
        key = (b_start, b_end)
        if key in seen_ranges:
            values.append(values[-1] if values else 0.0)
            continue
        seen_ranges.add(key)
        count = db.scalar(
            select(func.count())
            .select_from(column.parent.class_)
            .where(
                column >= _as_utc(b_start),
                column < _as_utc(b_end, end=True),
                *extra_filters,
            )
        ) or 0
        values.append(float(count))
    return values


def _build_category_breakdown(
    db: Session, batch_ids: set[UUID] | None = None
) -> tuple[int, list[CategoryBreakdownItem]]:
    query = (
        select(Course.category, func.count(func.distinct(BatchStudent.student_id)))
        .select_from(BatchStudent)
        .join(Batch, BatchStudent.batch_id == Batch.id)
        .join(Course, Batch.course_id == Course.id)
        .join(StudentProfile, BatchStudent.student_id == StudentProfile.id)
        .where(
            BatchStudent.status == "active",
            StudentProfile.is_archived.is_(False),
            Course.status == "active",
        )
    )
    if batch_ids is not None:
        if not batch_ids:
            return 0, []
        query = query.where(Batch.id.in_(batch_ids))

    rows = list(
        db.execute(query.group_by(Course.category)).all()
    )
    total_query = (
        select(func.count(func.distinct(BatchStudent.student_id)))
        .select_from(BatchStudent)
        .join(Batch, BatchStudent.batch_id == Batch.id)
        .join(Course, Batch.course_id == Course.id)
        .join(StudentProfile, BatchStudent.student_id == StudentProfile.id)
        .where(
            BatchStudent.status == "active",
            StudentProfile.is_archived.is_(False),
            Course.status == "active",
        )
    )
    if batch_ids is not None:
        total_query = total_query.where(Batch.id.in_(batch_ids))
    total_unique = int(db.scalar(total_query) or 0)

    if not rows:
        return total_unique, []

    sorted_rows = sorted(
        ((str(cat or "Uncategorized"), int(cnt)) for cat, cnt in rows),
        key=lambda item: (-item[1], item[0].lower()),
    )
    if len(sorted_rows) > 4:
        top = sorted_rows[:3]
        others_count = sum(cnt for _, cnt in sorted_rows[3:])
        grouped = top + [("Others", others_count)]
    else:
        grouped = sorted_rows

    denom = sum(cnt for _, cnt in grouped) or 1
    breakdown = [
        CategoryBreakdownItem(
            category=cat,
            count=cnt,
            percentage=round((cnt / denom) * 100.0, 1),
        )
        for cat, cnt in grouped
    ]
    return total_unique, breakdown


def _build_top_courses(
    db: Session, batch_ids: set[UUID] | None = None, limit: int = 4
) -> list[TopCourseItem]:
    query = (
        select(
            Course.id,
            Course.code,
            Course.title,
            func.count(func.distinct(BatchStudent.student_id)).label("enrolled_count"),
        )
        .select_from(Course)
        .join(Batch, Batch.course_id == Course.id)
        .join(BatchStudent, BatchStudent.batch_id == Batch.id)
        .join(StudentProfile, BatchStudent.student_id == StudentProfile.id)
        .where(
            Course.status == "active",
            BatchStudent.status == "active",
            StudentProfile.is_archived.is_(False),
        )
    )
    if batch_ids is not None:
        if not batch_ids:
            return []
        query = query.where(Batch.id.in_(batch_ids))

    rows = list(
        db.execute(
            query.group_by(Course.id, Course.code, Course.title)
            .order_by(func.count(func.distinct(BatchStudent.student_id)).desc(), Course.title.asc())
            .limit(limit)
        ).all()
    )
    if not rows:
        return []
    max_count = max(int(row[3]) for row in rows) or 1
    return [
        TopCourseItem(
            course_id=row[0],
            course_code=str(row[1]),
            course_title=str(row[2]),
            enrolled_count=int(row[3]),
            percentage=round((int(row[3]) / max_count) * 100.0, 1),
        )
        for row in rows
    ]


def _settings_or_defaults(db: Session) -> InstituteSetting | None:
    return db.get(InstituteSetting, 1)


def _settings_response(
    institute: InstituteSetting | None,
) -> InstituteSettingsRead:
    if institute is not None:
        return InstituteSettingsRead.model_validate(institute)
    return InstituteSettingsRead(
        name=settings.institute_name,
        address=settings.institute_address,
        phone=settings.institute_phone,
        email=settings.institute_email,
        website=settings.institute_website,
    )


@router.get("/dashboard/analytics", response_model=DashboardAnalytics)
def dashboard_analytics(
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
    period: Annotated[DashboardPeriod, Query()] = "this_month",
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> DashboardAnalytics:
    start, end, prev_start, prev_end = _resolve_period(period, date_from, date_to)
    start_dt = _as_utc(start)
    end_dt = _as_utc(end, end=True)
    prev_start_dt = _as_utc(prev_start)
    prev_end_dt = _as_utc(prev_end, end=True)

    cur_buckets = _split_buckets(start, end, 4)
    prev_buckets = _split_buckets(prev_start, prev_end, 4)
    long_range = (end - start).days > 35

    institute = _settings_response(_settings_or_defaults(db))
    role = Role(user.role)
    can_view_finance = role in {Role.SUPER_ADMIN, Role.ADMIN, Role.ACCOUNTANT}
    can_view_audit = role in {Role.SUPER_ADMIN, Role.ADMIN}

    kpis: list[DashboardKpiCard] = []
    category_breakdown: list[CategoryBreakdownItem] = []
    total_enrolled_students = 0
    collection_trend: list[TrendPoint] | None = None
    trend_max_amount: Decimal | None = None
    top_courses: list[TopCourseItem] = []
    recent_activities: list[DashboardActivity] = []

    if can_view_finance:
        total_students = int(
            db.scalar(
                select(func.count())
                .select_from(StudentProfile)
                .where(StudentProfile.is_archived.is_(False))
            )
            or 0
        )
        students_cur = int(
            db.scalar(
                select(func.count())
                .select_from(StudentProfile)
                .where(
                    StudentProfile.is_archived.is_(False),
                    StudentProfile.joining_date >= start,
                    StudentProfile.joining_date <= end,
                )
            )
            or 0
        )
        students_prev = int(
            db.scalar(
                select(func.count())
                .select_from(StudentProfile)
                .where(
                    StudentProfile.is_archived.is_(False),
                    StudentProfile.joining_date >= prev_start,
                    StudentProfile.joining_date <= prev_end,
                )
            )
            or 0
        )
        student_spark: list[float] = []
        for b_start, b_end in cur_buckets:
            cnt = int(
                db.scalar(
                    select(func.count())
                    .select_from(StudentProfile)
                    .where(
                        StudentProfile.is_archived.is_(False),
                        StudentProfile.joining_date >= b_start,
                        StudentProfile.joining_date <= b_end,
                    )
                )
                or 0
            )
            student_spark.append(float(cnt))

        active_courses = int(
            db.scalar(
                select(func.count())
                .select_from(Course)
                .where(Course.status == "active")
            )
            or 0
        )
        courses_cur = int(
            db.scalar(
                select(func.count())
                .select_from(Course)
                .where(
                    Course.status == "active",
                    Course.created_at >= start_dt,
                    Course.created_at < end_dt,
                )
            )
            or 0
        )
        courses_prev = int(
            db.scalar(
                select(func.count())
                .select_from(Course)
                .where(
                    Course.status == "active",
                    Course.created_at >= prev_start_dt,
                    Course.created_at < prev_end_dt,
                )
            )
            or 0
        )
        course_spark = _bucket_counts(
            db, Course.created_at, cur_buckets, Course.status == "active"
        )

        gross_cur, _, net_cur = collection_totals(db, start_dt, end_dt)
        _, _, net_prev = collection_totals(db, prev_start_dt, prev_end_dt)
        trend_points: list[TrendPoint] = []
        finance_spark: list[float] = []
        max_amt = Decimal("0.00")
        for idx, ((cb_start, cb_end), (pb_start, pb_end)) in enumerate(
            zip(cur_buckets, prev_buckets, strict=True)
        ):
            cur_val = collection_totals(
                db, _as_utc(cb_start), _as_utc(cb_end, end=True)
            )[2]
            prev_val = collection_totals(
                db, _as_utc(pb_start), _as_utc(pb_end, end=True)
            )[2]
            label = cb_start.strftime("%d %b") if long_range else f"W{idx + 1}"
            trend_points.append(
                TrendPoint(
                    label=label,
                    current_amount=cur_val,
                    previous_amount=prev_val,
                )
            )
            finance_spark.append(float(max(cur_val, Decimal("0.00"))))
            max_amt = max(max_amt, cur_val, prev_val)

        collection_trend = trend_points
        trend_max_amount = max_amt.quantize(Decimal("0.01"))

        certs_total = int(
            db.scalar(
                select(func.count())
                .select_from(Certificate)
                .where(Certificate.status == "issued")
            )
            or 0
        )
        certs_cur = int(
            db.scalar(
                select(func.count())
                .select_from(Certificate)
                .where(
                    Certificate.status == "issued",
                    Certificate.issue_date >= start,
                    Certificate.issue_date <= end,
                )
            )
            or 0
        )
        certs_prev = int(
            db.scalar(
                select(func.count())
                .select_from(Certificate)
                .where(
                    Certificate.status == "issued",
                    Certificate.issue_date >= prev_start,
                    Certificate.issue_date <= prev_end,
                )
            )
            or 0
        )
        cert_spark: list[float] = []
        for b_start, b_end in cur_buckets:
            cnt = int(
                db.scalar(
                    select(func.count())
                    .select_from(Certificate)
                    .where(
                        Certificate.status == "issued",
                        Certificate.issue_date >= b_start,
                        Certificate.issue_date <= b_end,
                    )
                )
                or 0
            )
            cert_spark.append(float(cnt))

        kpis = [
            DashboardKpiCard(
                key="total_students",
                label="Total Students",
                value=total_students,
                delta_percent=_delta_percent(students_cur, students_prev),
                tone="blue",
                sparkline=student_spark,
            ),
            DashboardKpiCard(
                key="courses_offered",
                label="Courses Offered",
                value=active_courses,
                delta_percent=_delta_percent(courses_cur, courses_prev),
                tone="green",
                sparkline=course_spark,
            ),
            DashboardKpiCard(
                key="total_collections",
                label="Total Collections",
                value=_format_inr(net_cur),
                raw_amount=net_cur,
                gross_value=_format_inr(gross_cur),
                delta_percent=_delta_percent(net_cur, net_prev),
                tone="purple",
                sparkline=finance_spark,
            ),
            DashboardKpiCard(
                key="certificates_issued",
                label="Certificates Issued",
                value=certs_total,
                delta_percent=_delta_percent(certs_cur, certs_prev),
                tone="orange",
                sparkline=cert_spark,
            ),
        ]

        total_enrolled_students, category_breakdown = _build_category_breakdown(db)
        top_courses = _build_top_courses(db, limit=4)

        # Recent activities (strictly real DB rows)
        students_recent = db.scalars(
            select(StudentProfile)
            .where(StudentProfile.is_archived.is_(False))
            .order_by(StudentProfile.created_at.desc())
            .limit(4)
        )
        recent_activities.extend(
            DashboardActivity(
                id=s.id,
                kind="student",
                summary=f"New student registered: {s.full_name}",
                occurred_at=_ensure_utc(s.created_at),
            )
            for s in students_recent
        )
        payments_recent = db.scalars(
            select(Payment)
            .order_by(Payment.paid_at.desc())
            .limit(4)
        )
        recent_activities.extend(
            DashboardActivity(
                id=p.id,
                kind="payment",
                summary=f"Payment received: {_format_inr(Decimal(p.amount))} ({p.payment_number})",
                occurred_at=_ensure_utc(p.paid_at),
            )
            for p in payments_recent
        )
        certs_recent = db.scalars(
            select(Certificate)
            .where(Certificate.status == "issued")
            .order_by(Certificate.created_at.desc())
            .limit(4)
        )
        recent_activities.extend(
            DashboardActivity(
                id=c.id,
                kind="certificate",
                summary=f"Certificate issued for {c.student_name}",
                occurred_at=_ensure_utc(c.issued_at or c.created_at),
            )
            for c in certs_recent
        )
        attendance_recent = db.execute(
            select(AttendanceSession, Batch.name)
            .join(Batch, AttendanceSession.batch_id == Batch.id)
            .order_by(AttendanceSession.created_at.desc())
            .limit(4)
        )
        recent_activities.extend(
            DashboardActivity(
                id=sess.id,
                kind="attendance",
                summary=f"Attendance updated for {batch_name}",
                occurred_at=_ensure_utc(sess.updated_at or sess.created_at),
            )
            for sess, batch_name in attendance_recent
        )
        enquiries_recent = db.scalars(
            select(Enquiry)
            .order_by(Enquiry.created_at.desc())
            .limit(4)
        )
        recent_activities.extend(
            DashboardActivity(
                id=enq.id,
                kind="enquiry",
                summary=f"New enquiry from {enq.full_name}",
                occurred_at=_ensure_utc(enq.created_at),
            )
            for enq in enquiries_recent
        )
        if can_view_audit:
            audit_recent = db.scalars(
                select(AuditLog)
                .order_by(AuditLog.occurred_at.desc())
                .limit(4)
            )
            recent_activities.extend(
                DashboardActivity(
                    id=ev.id,
                    kind="audit",
                    summary=ev.summary,
                    occurred_at=_ensure_utc(ev.occurred_at),
                )
                for ev in audit_recent
            )

    elif role is Role.TEACHER:
        teacher = db.scalar(
            select(TeacherProfile).where(TeacherProfile.user_id == user.id)
        )
        assigned_batch_ids: set[UUID] = set()
        if teacher is not None:
            assigned_batch_ids = set(
                db.scalars(
                    select(Batch.id).where(
                        Batch.teacher_id == teacher.id,
                        Batch.status != "archived",
                    )
                )
            )

        assigned_students = (
            int(
                db.scalar(
                    select(func.count(func.distinct(BatchStudent.student_id)))
                    .select_from(BatchStudent)
                    .join(StudentProfile, BatchStudent.student_id == StudentProfile.id)
                    .where(
                        BatchStudent.batch_id.in_(assigned_batch_ids),
                        BatchStudent.status == "active",
                        StudentProfile.is_archived.is_(False),
                    )
                )
                or 0
            )
            if assigned_batch_ids
            else 0
        )
        active_courses = int(
            db.scalar(
                select(func.count())
                .select_from(Course)
                .where(Course.status == "active")
            )
            or 0
        )
        sessions_cur = (
            int(
                db.scalar(
                    select(func.count())
                    .select_from(AttendanceSession)
                    .where(
                        AttendanceSession.batch_id.in_(assigned_batch_ids),
                        AttendanceSession.session_date >= start,
                        AttendanceSession.session_date <= end,
                    )
                )
                or 0
            )
            if assigned_batch_ids
            else 0
        )
        sessions_prev = (
            int(
                db.scalar(
                    select(func.count())
                    .select_from(AttendanceSession)
                    .where(
                        AttendanceSession.batch_id.in_(assigned_batch_ids),
                        AttendanceSession.session_date >= prev_start,
                        AttendanceSession.session_date <= prev_end,
                    )
                )
                or 0
            )
            if assigned_batch_ids
            else 0
        )
        session_spark: list[float] = []
        for b_start, b_end in cur_buckets:
            cnt = (
                int(
                    db.scalar(
                        select(func.count())
                        .select_from(AttendanceSession)
                        .where(
                            AttendanceSession.batch_id.in_(assigned_batch_ids),
                            AttendanceSession.session_date >= b_start,
                            AttendanceSession.session_date <= b_end,
                        )
                    )
                    or 0
                )
                if assigned_batch_ids
                else 0
            )
            session_spark.append(float(cnt))

        kpis = [
            DashboardKpiCard(
                key="assigned_batches",
                label="Assigned Batches",
                value=len(assigned_batch_ids),
                delta_percent=None,
                tone="blue",
                sparkline=[],
            ),
            DashboardKpiCard(
                key="assigned_students",
                label="Assigned Students",
                value=assigned_students,
                delta_percent=None,
                tone="green",
                sparkline=[],
            ),
            DashboardKpiCard(
                key="active_courses",
                label="Active Courses",
                value=active_courses,
                delta_percent=None,
                tone="purple",
                sparkline=[],
            ),
            DashboardKpiCard(
                key="attendance_sessions",
                label="Sessions Taken",
                value=sessions_cur,
                delta_percent=_delta_percent(sessions_cur, sessions_prev),
                tone="orange",
                sparkline=session_spark,
            ),
        ]
        total_enrolled_students, category_breakdown = _build_category_breakdown(
            db, batch_ids=assigned_batch_ids
        )
        top_courses = _build_top_courses(db, batch_ids=assigned_batch_ids, limit=4)

        if assigned_batch_ids:
            sess_rows = db.execute(
                select(AttendanceSession, Batch.name)
                .join(Batch, AttendanceSession.batch_id == Batch.id)
                .where(AttendanceSession.batch_id.in_(assigned_batch_ids))
                .order_by(AttendanceSession.created_at.desc())
                .limit(6)
            )
            recent_activities.extend(
                DashboardActivity(
                    id=sess.id,
                    kind="attendance",
                    summary=f"Attendance recorded for {batch_name}",
                    occurred_at=_ensure_utc(sess.updated_at or sess.created_at),
                )
                for sess, batch_name in sess_rows
            )

    else:  # Role.STUDENT
        student = db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == user.id)
        )
        published_courses = int(
            db.scalar(
                select(func.count())
                .select_from(Course)
                .where(Course.status == "active", Course.is_published.is_(True))
            )
            or 0
        )
        active_enrolments = 0
        my_certificates = 0
        present_cur = 0
        present_prev = 0
        att_spark: list[float] = []

        if student is not None:
            active_enrolments = int(
                db.scalar(
                    select(func.count())
                    .select_from(BatchStudent)
                    .where(
                        BatchStudent.student_id == student.id,
                        BatchStudent.status == "active",
                    )
                )
                or 0
            )
            my_certificates = int(
                db.scalar(
                    select(func.count())
                    .select_from(Certificate)
                    .where(
                        Certificate.student_id == student.id,
                        Certificate.status == "issued",
                    )
                )
                or 0
            )
            present_cur = int(
                db.scalar(
                    select(func.count())
                    .select_from(AttendanceRecord)
                    .join(AttendanceSession, AttendanceRecord.session_id == AttendanceSession.id)
                    .where(
                        AttendanceRecord.student_id == student.id,
                        AttendanceRecord.status.in_(("present", "late")),
                        AttendanceSession.session_date >= start,
                        AttendanceSession.session_date <= end,
                    )
                )
                or 0
            )
            present_prev = int(
                db.scalar(
                    select(func.count())
                    .select_from(AttendanceRecord)
                    .join(AttendanceSession, AttendanceRecord.session_id == AttendanceSession.id)
                    .where(
                        AttendanceRecord.student_id == student.id,
                        AttendanceRecord.status.in_(("present", "late")),
                        AttendanceSession.session_date >= prev_start,
                        AttendanceSession.session_date <= prev_end,
                    )
                )
                or 0
            )
            for b_start, b_end in cur_buckets:
                cnt = int(
                    db.scalar(
                        select(func.count())
                        .select_from(AttendanceRecord)
                        .join(AttendanceSession, AttendanceRecord.session_id == AttendanceSession.id)
                        .where(
                            AttendanceRecord.student_id == student.id,
                            AttendanceRecord.status.in_(("present", "late")),
                            AttendanceSession.session_date >= b_start,
                            AttendanceSession.session_date <= b_end,
                        )
                    )
                    or 0
                )
                att_spark.append(float(cnt))

            own_certs = db.scalars(
                select(Certificate)
                .where(
                    Certificate.student_id == student.id,
                    Certificate.status == "issued",
                )
                .order_by(Certificate.created_at.desc())
                .limit(4)
            )
            recent_activities.extend(
                DashboardActivity(
                    id=c.id,
                    kind="certificate",
                    summary=f"Certificate issued for {c.course_name}",
                    occurred_at=_ensure_utc(c.issued_at or c.created_at),
                )
                for c in own_certs
            )
            own_att = db.execute(
                select(AttendanceRecord, Batch.name, AttendanceSession.session_date)
                .join(AttendanceSession, AttendanceRecord.session_id == AttendanceSession.id)
                .join(Batch, AttendanceSession.batch_id == Batch.id)
                .where(AttendanceRecord.student_id == student.id)
                .order_by(AttendanceRecord.created_at.desc())
                .limit(4)
            )
            recent_activities.extend(
                DashboardActivity(
                    id=rec.id,
                    kind="attendance",
                    summary=f"Marked {rec.status} in {batch_name} ({s_date.isoformat()})",
                    occurred_at=_ensure_utc(rec.updated_at or rec.created_at),
                )
                for rec, batch_name, s_date in own_att
            )

        kpis = [
            DashboardKpiCard(
                key="active_enrolments",
                label="My Enrolments",
                value=active_enrolments,
                delta_percent=None,
                tone="blue",
                sparkline=[],
            ),
            DashboardKpiCard(
                key="published_courses",
                label="Published Courses",
                value=published_courses,
                delta_percent=None,
                tone="green",
                sparkline=[],
            ),
            DashboardKpiCard(
                key="my_certificates",
                label="My Certificates",
                value=my_certificates,
                delta_percent=None,
                tone="purple",
                sparkline=[],
            ),
            DashboardKpiCard(
                key="attendance_present",
                label="Classes Attended",
                value=present_cur,
                delta_percent=_delta_percent(present_cur, present_prev),
                tone="orange",
                sparkline=att_spark,
            ),
        ]
        total_enrolled_students = active_enrolments

    recent_activities.sort(key=lambda item: item.occurred_at, reverse=True)

    return DashboardAnalytics(
        period=period,
        date_from=start,
        date_to=end,
        previous_from=prev_start,
        previous_to=prev_end,
        institute_name=institute.name,
        institute_address=institute.address,
        currency="INR",
        kpis=kpis,
        total_enrolled_students=total_enrolled_students,
        category_breakdown=category_breakdown,
        collection_trend=collection_trend,
        trend_max_amount=trend_max_amount,
        top_courses=top_courses,
        recent_activities=recent_activities[:6],
        can_view_finance=can_view_finance,
        can_view_audit=can_view_audit,
    )


@router.get("/dashboard/summary", response_model=DashboardSummary)
def dashboard_summary(
    db: DbSession,
    user: Annotated[User, Depends(get_current_user)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> DashboardSummary:
    start, end = _date_window(date_from, date_to)
    cards: list[DashboardMetric] = []
    roles = {Role.SUPER_ADMIN, Role.ADMIN}

    if Role(user.role) in roles:
        cards.extend(
            [
                DashboardMetric(
                    key="active_courses",
                    label="Active courses",
                    value=db.scalar(
                        select(func.count()).select_from(Course).where(
                            Course.status == "active"
                        )
                    )
                    or 0,
                ),
                DashboardMetric(
                    key="new_enquiries",
                    label="New enquiries",
                    value=db.scalar(
                        select(func.count())
                        .select_from(Enquiry)
                        .where(
                            Enquiry.created_at >= _as_utc(start),
                            Enquiry.created_at < _as_utc(end, end=True),
                        )
                    )
                    or 0,
                ),
                DashboardMetric(
                    key="issued_certificates",
                    label="Issued certificates",
                    value=db.scalar(
                        select(func.count())
                        .select_from(Certificate)
                        .where(Certificate.status == "issued")
                    )
                    or 0,
                ),
                DashboardMetric(
                    key="active_accounts",
                    label="Active accounts",
                    value=db.scalar(
                        select(func.count())
                        .select_from(User)
                        .where(User.is_active.is_(True))
                    )
                    or 0,
                ),
            ]
        )
    elif Role(user.role) is Role.ACCOUNTANT:
        cards.append(
            DashboardMetric(
                key="new_enquiries",
                label="New enquiries",
                value=db.scalar(
                    select(func.count())
                    .select_from(Enquiry)
                    .where(
                        Enquiry.created_at >= _as_utc(start),
                        Enquiry.created_at < _as_utc(end, end=True),
                    )
                )
                or 0,
            )
        )
    elif Role(user.role) in {Role.TEACHER, Role.STUDENT}:
        cards.append(
            DashboardMetric(
                key="published_courses",
                label="Published courses",
                value=db.scalar(
                    select(func.count())
                    .select_from(Course)
                    .where(
                        Course.status == "active",
                        Course.is_published.is_(True),
                    )
                )
                or 0,
            )
        )

    activity: list[DashboardActivity] = []
    if Role(user.role) in roles | {Role.ACCOUNTANT}:
        enquiries = db.scalars(
            select(Enquiry)
            .where(
                Enquiry.created_at >= _as_utc(start),
                Enquiry.created_at < _as_utc(end, end=True),
            )
            .order_by(Enquiry.created_at.desc())
            .limit(8)
        )
        activity.extend(
            DashboardActivity(
                id=enquiry.id,
                kind="enquiry",
                summary="New enquiry received",
                occurred_at=enquiry.created_at,
            )
            for enquiry in enquiries
        )
    if Role(user.role) in roles:
        audit_events = db.scalars(
            select(AuditLog)
            .where(
                AuditLog.occurred_at >= _as_utc(start),
                AuditLog.occurred_at < _as_utc(end, end=True),
            )
            .order_by(AuditLog.occurred_at.desc())
            .limit(8)
        )
        activity.extend(
            DashboardActivity(
                id=event.id,
                kind="audit",
                summary=event.summary,
                occurred_at=event.occurred_at,
            )
            for event in audit_events
        )
    activity.sort(key=lambda event: event.occurred_at, reverse=True)

    return DashboardSummary(
        date_from=start,
        date_to=end,
        metrics=cards,
        activity=activity[:8],
    )


@router.get("/settings/institute", response_model=InstituteSettingsRead)
def get_institute_settings(db: DbSession, _: AdminUser) -> InstituteSettingsRead:
    return _settings_response(_settings_or_defaults(db))


@router.put("/settings/institute", response_model=InstituteSettingsRead)
def update_institute_settings(
    body: InstituteSettingsUpdate,
    db: DbSession,
    actor: SuperAdmin,
) -> InstituteSettingsRead:
    institute = _settings_or_defaults(db)
    if institute is None:
        institute = InstituteSetting(id=1, **body.model_dump())
        db.add(institute)
    else:
        for field, value in body.model_dump().items():
            setattr(institute, field, value)
    db.add(
        AuditLog(
            actor_id=actor.id,
            action="institute.settings.updated",
            entity_type="institute_settings",
            summary="Institute profile updated",
        )
    )
    db.commit()
    db.refresh(institute)
    return _settings_response(institute)


@router.get("/audit", response_model=list[AuditLogRead])
def list_audit_logs(
    db: DbSession,
    _: AdminUser,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AuditLog]:
    return list(
        db.scalars(
            select(AuditLog)
            .order_by(AuditLog.occurred_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
