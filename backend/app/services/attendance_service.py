"""Domain services for Phase 8: batch attendance and optional assessments/results."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import math
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Assessment,
    AssessmentResult,
    AttendanceRecord,
    AttendanceSession,
    AuditLog,
    Batch,
    BatchStudent,
    Role,
    StudentProfile,
    TeacherProfile,
    User,
)
from app.schemas.attendance import (
    AssessmentCreate,
    AssessmentDetail,
    AssessmentRead,
    AssessmentResultInput,
    AssessmentResultRead,
    AssessmentUpdate,
    AttendanceRecordInput,
    AttendanceRecordRead,
    AttendanceSessionCreate,
    AttendanceSessionDetail,
    AttendanceSessionSummary,
    StudentAssessmentResultEntry,
    StudentAttendanceEntry,
    StudentAttendanceSummary,
)
from app.schemas.student import PaginatedResponse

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


def _total_pages(total: int, page_size: int) -> int:
    return max(1, math.ceil(total / page_size)) if total > 0 else 1


def _get_teacher_profile_or_403(db: Session, actor: User) -> TeacherProfile:
    teacher = db.scalar(
        select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
    )
    if teacher is None:
        raise HTTPException(
            status_code=403,
            detail="No teacher profile is linked to this account.",
        )
    return teacher


def _ensure_batch_access(db: Session, actor: User, batch: Batch) -> None:
    role = Role(actor.role)
    if role in {Role.SUPER_ADMIN, Role.ADMIN}:
        return
    if role is Role.TEACHER:
        teacher = _get_teacher_profile_or_403(db, actor)
        if batch.teacher_id != teacher.id:
            raise HTTPException(
                status_code=403,
                detail="You can only manage attendance and assessments for your assigned batches.",
            )
        return
    raise HTTPException(
        status_code=403,
        detail="You do not have permission to access this batch.",
    )


def _ensure_students_enrolled(
    db: Session, batch_id: UUID, student_ids: list[UUID]
) -> None:
    if not student_ids:
        return
    enrolled = set(
        db.scalars(
            select(BatchStudent.student_id).where(
                BatchStudent.batch_id == batch_id,
                BatchStudent.student_id.in_(student_ids),
            )
        ).all()
    )
    missing = [str(sid) for sid in student_ids if sid not in enrolled]
    if missing:
        raise HTTPException(
            status_code=422,
            detail="All students must be enrolled in the selected batch.",
        )


def _session_counts(records: list[AttendanceRecord]) -> dict[str, int]:
    counts = {"present": 0, "absent": 0, "late": 0, "excused": 0}
    for r in records:
        if r.status in counts:
            counts[r.status] += 1
    return counts


def _session_summary(session: AttendanceSession) -> AttendanceSessionSummary:
    counts = _session_counts(session.records)
    return AttendanceSessionSummary(
        id=session.id,
        batch_id=session.batch_id,
        batch_code=session.batch.code,
        batch_name=session.batch.name,
        course_title=session.batch.course.title,
        session_date=session.session_date,
        topic=session.topic,
        notes=session.notes,
        total_records=len(session.records),
        present_count=counts["present"],
        absent_count=counts["absent"],
        late_count=counts["late"],
        excused_count=counts["excused"],
        created_at=session.created_at,
    )


def _session_detail(session: AttendanceSession) -> AttendanceSessionDetail:
    summary = _session_summary(session)
    recs = sorted(session.records, key=lambda r: r.student.full_name.lower())
    return AttendanceSessionDetail(
        **summary.model_dump(),
        records=[
            AttendanceRecordRead(
                id=r.id,
                session_id=r.session_id,
                student_id=r.student_id,
                admission_number=r.student.admission_number,
                student_name=r.student.full_name,
                status=r.status,  # type: ignore[arg-type]
                remarks=r.remarks,
            )
            for r in recs
        ],
    )


def _load_session(db: Session, session_id: UUID) -> AttendanceSession:
    session = db.scalar(
        select(AttendanceSession)
        .options(
            selectinload(AttendanceSession.batch).selectinload(Batch.course),
            selectinload(AttendanceSession.records).selectinload(
                AttendanceRecord.student
            ),
        )
        .execution_options(populate_existing=True)
        .where(AttendanceSession.id == session_id)
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Attendance session not found.")
    return session


def _load_assessment(db: Session, assessment_id: UUID) -> Assessment:
    assessment = db.scalar(
        select(Assessment)
        .options(
            selectinload(Assessment.batch).selectinload(Batch.course),
            selectinload(Assessment.results).selectinload(AssessmentResult.student),
        )
        .execution_options(populate_existing=True)
        .where(Assessment.id == assessment_id)
    )
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    return assessment


def _assessment_read(assessment: Assessment) -> AssessmentRead:
    return AssessmentRead(
        id=assessment.id,
        batch_id=assessment.batch_id,
        batch_code=assessment.batch.code,
        batch_name=assessment.batch.name,
        course_title=assessment.batch.course.title,
        title=assessment.title,
        assessment_type=assessment.assessment_type,  # type: ignore[arg-type]
        max_marks=assessment.max_marks,
        pass_marks=assessment.pass_marks,
        assessment_date=assessment.assessment_date,
        description=assessment.description,
        is_released=assessment.is_released,
        result_count=len(assessment.results),
    )


def _assessment_detail(assessment: Assessment) -> AssessmentDetail:
    base = _assessment_read(assessment)
    rows = sorted(assessment.results, key=lambda r: r.student.full_name.lower())
    return AssessmentDetail(
        **base.model_dump(),
        results=[
            AssessmentResultRead(
                id=r.id,
                assessment_id=r.assessment_id,
                student_id=r.student_id,
                admission_number=r.student.admission_number,
                student_name=r.student.full_name,
                status=r.status,  # type: ignore[arg-type]
                marks_obtained=r.marks_obtained,
                grade=r.grade,
                remarks=r.remarks,
                passed=(
                    r.marks_obtained >= assessment.pass_marks
                    if r.status == "graded" and r.marks_obtained is not None
                    else None
                ),
            )
            for r in rows
        ],
    )


class AttendanceService:
    @staticmethod
    def create_session(
        db: Session, body: AttendanceSessionCreate, actor: User
    ) -> AttendanceSessionDetail:
        batch = db.get(Batch, body.batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        _ensure_batch_access(db, actor, batch)

        existing = db.scalar(
            select(AttendanceSession.id).where(
                AttendanceSession.batch_id == body.batch_id,
                AttendanceSession.session_date == body.session_date,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail=f"An attendance session for batch '{batch.code}' on {body.session_date} already exists.",
            )

        _ensure_students_enrolled(
            db, batch.id, [r.student_id for r in body.records]
        )

        session = AttendanceSession(
            batch_id=batch.id,
            session_date=body.session_date,
            topic=body.topic,
            notes=body.notes,
            taken_by_id=actor.id,
        )
        db.add(session)
        try:
            db.flush()
            for rec in body.records:
                db.add(
                    AttendanceRecord(
                        session_id=session.id,
                        student_id=rec.student_id,
                        status=rec.status,
                        remarks=rec.remarks,
                        marked_by_id=actor.id,
                    )
                )
            _audit(
                db,
                actor,
                "attendance.session_created",
                "attendance_session",
                session.id,
                f"Attendance session created for {batch.code} on {body.session_date} ({len(body.records)} record(s))",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Duplicate attendance session or student record detected.",
            ) from exc

        return _session_detail(_load_session(db, session.id))

    @staticmethod
    def list_sessions(
        db: Session,
        actor: User,
        *,
        batch_id: UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[AttendanceSessionSummary]:
        query = select(AttendanceSession).options(
            selectinload(AttendanceSession.batch).selectinload(Batch.course),
            selectinload(AttendanceSession.records),
        )
        count_query = select(func.count(AttendanceSession.id))
        filters = []

        if Role(actor.role) is Role.TEACHER:
            teacher = _get_teacher_profile_or_403(db, actor)
            assigned_ids = select(Batch.id).where(Batch.teacher_id == teacher.id)
            filters.append(AttendanceSession.batch_id.in_(assigned_ids))
        if batch_id is not None:
            filters.append(AttendanceSession.batch_id == batch_id)
        if date_from is not None:
            filters.append(AttendanceSession.session_date >= date_from)
        if date_to is not None:
            filters.append(AttendanceSession.session_date <= date_to)
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = db.scalar(count_query) or 0
        sessions = list(
            db.scalars(
                query.order_by(
                    AttendanceSession.session_date.desc(), AttendanceSession.id
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[_session_summary(s) for s in sessions],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_session(
        db: Session, session_id: UUID, actor: User
    ) -> AttendanceSessionDetail:
        session = _load_session(db, session_id)
        _ensure_batch_access(db, actor, session.batch)
        return _session_detail(session)

    @staticmethod
    def upsert_records(
        db: Session,
        session_id: UUID,
        records: list[AttendanceRecordInput],
        actor: User,
    ) -> AttendanceSessionDetail:
        session = _load_session(db, session_id)
        _ensure_batch_access(db, actor, session.batch)
        _ensure_students_enrolled(
            db, session.batch_id, [r.student_id for r in records]
        )

        existing_map = {r.student_id: r for r in session.records}
        for item in records:
            if item.student_id in existing_map:
                rec = existing_map[item.student_id]
                rec.status = item.status
                rec.remarks = item.remarks
                rec.marked_by_id = actor.id
            else:
                db.add(
                    AttendanceRecord(
                        session_id=session.id,
                        student_id=item.student_id,
                        status=item.status,
                        remarks=item.remarks,
                        marked_by_id=actor.id,
                    )
                )
        _audit(
            db,
            actor,
            "attendance.records_updated",
            "attendance_session",
            session.id,
            f"Updated {len(records)} attendance record(s) for {session.batch.code} ({session.session_date})",
        )
        db.commit()
        return _session_detail(_load_session(db, session.id))

    @staticmethod
    def get_student_attendance(
        db: Session, student_id: UUID, actor: User
    ) -> StudentAttendanceSummary:
        role = Role(actor.role)
        if role is Role.STUDENT:
            me = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if me is None or me.id != student_id:
                raise HTTPException(
                    status_code=403,
                    detail="You can only view your own attendance.",
                )
        elif role is Role.TEACHER:
            teacher = _get_teacher_profile_or_403(db, actor)
            allowed = db.scalar(
                select(BatchStudent.id)
                .join(Batch, Batch.id == BatchStudent.batch_id)
                .where(
                    BatchStudent.student_id == student_id,
                    Batch.teacher_id == teacher.id,
                )
                .limit(1)
            )
            if allowed is None:
                raise HTTPException(
                    status_code=403,
                    detail="You can only view attendance for students in your assigned batches.",
                )

        student = db.get(StudentProfile, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")

        query = (
            select(AttendanceRecord)
            .join(AttendanceSession, AttendanceSession.id == AttendanceRecord.session_id)
            .join(Batch, Batch.id == AttendanceSession.batch_id)
            .options(
                selectinload(AttendanceRecord.session)
                .selectinload(AttendanceSession.batch)
                .selectinload(Batch.course)
            )
            .where(AttendanceRecord.student_id == student_id)
            .order_by(AttendanceSession.session_date.desc())
        )
        if role is Role.TEACHER:
            teacher = _get_teacher_profile_or_403(db, actor)
            query = query.where(Batch.teacher_id == teacher.id)

        records = list(db.scalars(query))
        counts = _session_counts(records)
        total = len(records)
        attended = counts["present"] + counts["late"]
        percentage = (
            (Decimal(attended) * Decimal("100") / Decimal(total)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if total > 0
            else ZERO
        )
        return StudentAttendanceSummary(
            student_id=student.id,
            admission_number=student.admission_number,
            full_name=student.full_name,
            total_sessions=total,
            present_count=counts["present"],
            absent_count=counts["absent"],
            late_count=counts["late"],
            excused_count=counts["excused"],
            attendance_percentage=percentage,
            entries=[
                StudentAttendanceEntry(
                    session_id=r.session_id,
                    batch_code=r.session.batch.code,
                    batch_name=r.session.batch.name,
                    course_title=r.session.batch.course.title,
                    session_date=r.session.session_date,
                    topic=r.session.topic,
                    status=r.status,  # type: ignore[arg-type]
                    remarks=r.remarks,
                )
                for r in records
            ],
        )

    @staticmethod
    def get_my_attendance(db: Session, actor: User) -> StudentAttendanceSummary:
        me = db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == actor.id)
        )
        if me is None:
            raise HTTPException(
                status_code=404, detail="No student profile is linked to this account."
            )
        return AttendanceService.get_student_attendance(db, me.id, actor)


class AssessmentService:
    @staticmethod
    def create_assessment(
        db: Session, body: AssessmentCreate, actor: User
    ) -> AssessmentDetail:
        batch = db.get(Batch, body.batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        _ensure_batch_access(db, actor, batch)

        assessment = Assessment(
            batch_id=batch.id,
            title=body.title,
            assessment_type=body.assessment_type,
            max_marks=body.max_marks,
            pass_marks=body.pass_marks,
            assessment_date=body.assessment_date,
            description=body.description,
            is_released=body.is_released,
            created_by_id=actor.id,
        )
        db.add(assessment)
        db.flush()
        _audit(
            db,
            actor,
            "assessment.created",
            "assessment",
            assessment.id,
            f"Assessment created for {batch.code}: {assessment.title}",
        )
        db.commit()
        return _assessment_detail(_load_assessment(db, assessment.id))

    @staticmethod
    def list_assessments(
        db: Session,
        actor: User,
        *,
        batch_id: UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[AssessmentRead]:
        query = select(Assessment).options(
            selectinload(Assessment.batch).selectinload(Batch.course),
            selectinload(Assessment.results),
        )
        count_query = select(func.count(Assessment.id))
        filters = []
        if Role(actor.role) is Role.TEACHER:
            teacher = _get_teacher_profile_or_403(db, actor)
            assigned_ids = select(Batch.id).where(Batch.teacher_id == teacher.id)
            filters.append(Assessment.batch_id.in_(assigned_ids))
        if batch_id is not None:
            filters.append(Assessment.batch_id == batch_id)
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)
        total = db.scalar(count_query) or 0
        items = list(
            db.scalars(
                query.order_by(Assessment.assessment_date.desc(), Assessment.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[_assessment_read(a) for a in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_assessment(
        db: Session, assessment_id: UUID, actor: User
    ) -> AssessmentDetail:
        assessment = _load_assessment(db, assessment_id)
        _ensure_batch_access(db, actor, assessment.batch)
        return _assessment_detail(assessment)

    @staticmethod
    def update_assessment(
        db: Session, assessment_id: UUID, body: AssessmentUpdate, actor: User
    ) -> AssessmentDetail:
        assessment = _load_assessment(db, assessment_id)
        _ensure_batch_access(db, actor, assessment.batch)
        data = body.model_dump(exclude_unset=True)
        new_max = data.get("max_marks", assessment.max_marks)
        new_pass = data.get("pass_marks", assessment.pass_marks)
        if new_pass > new_max:
            raise HTTPException(
                status_code=422, detail="pass_marks cannot exceed max_marks."
            )
        for field, value in data.items():
            setattr(assessment, field, value)
        _audit(
            db,
            actor,
            "assessment.updated",
            "assessment",
            assessment.id,
            f"Assessment updated: {assessment.title} (released={assessment.is_released})",
        )
        db.commit()
        return _assessment_detail(_load_assessment(db, assessment.id))

    @staticmethod
    def upsert_results(
        db: Session,
        assessment_id: UUID,
        results: list[AssessmentResultInput],
        actor: User,
    ) -> AssessmentDetail:
        assessment = _load_assessment(db, assessment_id)
        _ensure_batch_access(db, actor, assessment.batch)
        _ensure_students_enrolled(
            db, assessment.batch_id, [r.student_id for r in results]
        )

        existing_map = {r.student_id: r for r in assessment.results}
        for item in results:
            if (
                item.marks_obtained is not None
                and item.marks_obtained > assessment.max_marks
            ):
                raise HTTPException(
                    status_code=422,
                    detail=f"marks_obtained ({item.marks_obtained}) cannot exceed max_marks ({assessment.max_marks}).",
                )
            marks = item.marks_obtained if item.status == "graded" else None
            if item.student_id in existing_map:
                rec = existing_map[item.student_id]
                rec.status = item.status
                rec.marks_obtained = marks
                rec.grade = item.grade
                rec.remarks = item.remarks
                rec.graded_by_id = actor.id
            else:
                db.add(
                    AssessmentResult(
                        assessment_id=assessment.id,
                        student_id=item.student_id,
                        status=item.status,
                        marks_obtained=marks,
                        grade=item.grade,
                        remarks=item.remarks,
                        graded_by_id=actor.id,
                    )
                )
        _audit(
            db,
            actor,
            "assessment.results_updated",
            "assessment",
            assessment.id,
            f"Updated {len(results)} result(s) for {assessment.title}",
        )
        db.commit()
        return _assessment_detail(_load_assessment(db, assessment.id))

    @staticmethod
    def get_student_results(
        db: Session, student_id: UUID, actor: User
    ) -> list[StudentAssessmentResultEntry]:
        role = Role(actor.role)
        if role is Role.STUDENT:
            me = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if me is None or me.id != student_id:
                raise HTTPException(
                    status_code=403,
                    detail="You can only view your own assessment results.",
                )
        elif role is Role.TEACHER:
            teacher = _get_teacher_profile_or_403(db, actor)
            allowed = db.scalar(
                select(BatchStudent.id)
                .join(Batch, Batch.id == BatchStudent.batch_id)
                .where(
                    BatchStudent.student_id == student_id,
                    Batch.teacher_id == teacher.id,
                )
                .limit(1)
            )
            if allowed is None:
                raise HTTPException(
                    status_code=403,
                    detail="You can only view results for students in your assigned batches.",
                )

        query = (
            select(AssessmentResult)
            .join(Assessment, Assessment.id == AssessmentResult.assessment_id)
            .join(Batch, Batch.id == Assessment.batch_id)
            .options(
                selectinload(AssessmentResult.assessment)
                .selectinload(Assessment.batch)
                .selectinload(Batch.course)
            )
            .where(AssessmentResult.student_id == student_id)
            .order_by(Assessment.assessment_date.desc())
        )
        if role is Role.STUDENT:
            query = query.where(Assessment.is_released.is_(True))
        elif role is Role.TEACHER:
            teacher = _get_teacher_profile_or_403(db, actor)
            query = query.where(Batch.teacher_id == teacher.id)

        rows = list(db.scalars(query))
        return [
            StudentAssessmentResultEntry(
                assessment_id=r.assessment_id,
                batch_code=r.assessment.batch.code,
                course_title=r.assessment.batch.course.title,
                title=r.assessment.title,
                assessment_type=r.assessment.assessment_type,  # type: ignore[arg-type]
                assessment_date=r.assessment.assessment_date,
                max_marks=r.assessment.max_marks,
                pass_marks=r.assessment.pass_marks,
                status=r.status,  # type: ignore[arg-type]
                marks_obtained=r.marks_obtained,
                grade=r.grade,
                passed=(
                    r.marks_obtained >= r.assessment.pass_marks
                    if r.status == "graded" and r.marks_obtained is not None
                    else None
                ),
                remarks=r.remarks,
            )
            for r in rows
        ]

    @staticmethod
    def get_my_results(
        db: Session, actor: User
    ) -> list[StudentAssessmentResultEntry]:
        me = db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == actor.id)
        )
        if me is None:
            raise HTTPException(
                status_code=404, detail="No student profile is linked to this account."
            )
        return AssessmentService.get_student_results(db, me.id, actor)
