"""Domain services for Phase 6: courses, batches, teachers, staff, students, enrolments."""

from datetime import UTC, date, datetime
from decimal import Decimal
import math
import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import (
    AuditLog,
    Batch,
    BatchStudent,
    Course,
    CourseModule,
    Role,
    StaffProfile,
    StudentProfile,
    TeacherProfile,
    User,
)
from app.schemas.student import (
    BatchCapacityInfo,
    BatchCreate,
    BatchRead,
    BatchStudentRead,
    BatchSummary,
    BatchUpdate,
    CourseCreate,
    CourseManageRead,
    CourseModuleRead,
    CourseSummary,
    CourseUpdate,
    DuplicateCheckResult,
    EnrolmentCreate,
    EnrolmentUpdate,
    PaginatedResponse,
    StaffProfileCreate,
    StaffProfileRead,
    StaffProfileUpdate,
    StudentProfileCreate,
    StudentProfileDetail,
    StudentProfileRead,
    StudentProfileUpdate,
    StudentSelfContactUpdate,
    StudentSummary,
    TeacherProfileCreate,
    TeacherProfileDetail,
    TeacherProfileRead,
    TeacherProfileUpdate,
    TeacherSummary,
)
from app.services.code_generator import next_code


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:120] or "course"


def _normalize_phone_digits(phone: str) -> str:
    return "".join(ch for ch in phone if ch.isdigit())


def _phones_match(left: str, right: str) -> bool:
    a = _normalize_phone_digits(left)
    b = _normalize_phone_digits(right)
    if not a or not b:
        return False
    if a == b:
        return True
    return len(a) >= 10 and len(b) >= 10 and a[-10:] == b[-10:]


def _normalize_name(name: str) -> str:
    return " ".join(name.lower().split())


def _total_pages(total: int, page_size: int) -> int:
    return max(1, math.ceil(total / page_size)) if total > 0 else 1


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


def _is_admin(user: User) -> bool:
    return Role(user.role) in {Role.SUPER_ADMIN, Role.ADMIN}


def _ensure_user_link_available(
    db: Session,
    user_id: UUID | None,
    model_cls: type[StudentProfile] | type[TeacherProfile] | type[StaffProfile],
    exclude_id: UUID | None = None,
) -> None:
    if user_id is None:
        return
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Linked user account not found.")
    query = select(model_cls).where(model_cls.user_id == user_id)
    if exclude_id is not None:
        query = query.where(model_cls.id != exclude_id)
    if db.scalar(query) is not None:
        raise HTTPException(
            status_code=409,
            detail="This user account is already linked to another profile.",
        )


def _active_enrolled_count(db: Session, batch_id: UUID) -> int:
    return (
        db.scalar(
            select(func.count(BatchStudent.id)).where(
                BatchStudent.batch_id == batch_id,
                BatchStudent.status == "active",
            )
        )
        or 0
    )


def _batch_to_read(db: Session, batch: Batch, enrolled_count: int | None = None) -> BatchRead:
    count = (
        enrolled_count
        if enrolled_count is not None
        else _active_enrolled_count(db, batch.id)
    )
    return BatchRead(
        id=batch.id,
        code=batch.code,
        name=batch.name,
        course_id=batch.course_id,
        teacher_id=batch.teacher_id,
        start_date=batch.start_date,
        end_date=batch.end_date,
        schedule=batch.schedule,
        capacity=batch.capacity,
        classroom=batch.classroom,
        status=batch.status,  # type: ignore[arg-type]
        enrolled_count=count,
        available_slots=max(0, batch.capacity - count),
        created_at=batch.created_at,
        updated_at=batch.updated_at,
        course=CourseSummary.model_validate(batch.course) if batch.course else None,
        teacher=TeacherSummary.model_validate(batch.teacher) if batch.teacher else None,
    )


def _enrolment_to_read(enrolment: BatchStudent) -> BatchStudentRead:
    net_fee = max(Decimal("0.00"), enrolment.agreed_fee - enrolment.discount_amount)
    return BatchStudentRead(
        id=enrolment.id,
        batch_id=enrolment.batch_id,
        student_id=enrolment.student_id,
        enrolment_date=enrolment.enrolment_date,
        status=enrolment.status,  # type: ignore[arg-type]
        agreed_fee=enrolment.agreed_fee,
        discount_amount=enrolment.discount_amount,
        net_fee=net_fee,
        capacity_override=enrolment.capacity_override,
        capacity_override_reason=enrolment.capacity_override_reason,
        notes=enrolment.notes,
        created_at=enrolment.created_at,
        updated_at=enrolment.updated_at,
        batch=BatchSummary.model_validate(enrolment.batch) if enrolment.batch else None,
        student=(
            StudentSummary.model_validate(enrolment.student)
            if enrolment.student
            else None
        ),
    )


def _student_to_read(
    student: StudentProfile, active_enrolment_count: int = 0
) -> StudentProfileRead:
    base = StudentProfileRead.model_validate(student)
    return base.model_copy(update={"active_enrolment_count": active_enrolment_count})


def _teacher_to_read(
    teacher: TeacherProfile, assigned_batch_count: int = 0
) -> TeacherProfileRead:
    base = TeacherProfileRead.model_validate(teacher)
    return base.model_copy(update={"assigned_batch_count": assigned_batch_count})


# =====================================================================
# Course Service
# =====================================================================


class CourseService:
    @staticmethod
    def _to_read(db: Session, course: Course) -> CourseManageRead:
        batch_count = (
            db.scalar(
                select(func.count(Batch.id)).where(Batch.course_id == course.id)
            )
            or 0
        )
        enrolment_count = (
            db.scalar(
                select(func.count(BatchStudent.id))
                .join(Batch, Batch.id == BatchStudent.batch_id)
                .where(Batch.course_id == course.id, BatchStudent.status == "active")
            )
            or 0
        )
        return CourseManageRead(
            id=course.id,
            code=course.code,
            slug=course.slug,
            title=course.title,
            category=course.category,
            short_description=course.short_description,
            description=course.description,
            duration=course.duration,
            eligibility=course.eligibility,
            learning_outcomes=list(course.learning_outcomes or []),
            mode=course.mode,  # type: ignore[arg-type]
            fee_amount=course.fee_amount,
            currency=course.currency,
            internship_available=course.internship_available,
            is_published=course.is_published,
            status=course.status,  # type: ignore[arg-type]
            modules=[CourseModuleRead.model_validate(m) for m in course.modules],
            batch_count=batch_count,
            active_enrolment_count=enrolment_count,
            created_at=course.created_at,
            updated_at=course.updated_at,
        )

    @staticmethod
    def list_courses(
        db: Session,
        *,
        search: str | None = None,
        category: str | None = None,
        mode: str | None = None,
        status: str | None = None,
        is_published: bool | None = None,
        sort_by: str = "title",
        sort_dir: str = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[CourseManageRead]:
        query = select(Course).options(selectinload(Course.modules))
        count_query = select(func.count(Course.id))
        filters = []
        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    Course.title.ilike(like),
                    Course.code.ilike(like),
                    Course.category.ilike(like),
                )
            )
        if category:
            filters.append(func.lower(Course.category) == category.strip().lower())
        if mode:
            filters.append(Course.mode == mode)
        if status:
            filters.append(Course.status == status)
        if is_published is not None:
            filters.append(Course.is_published.is_(is_published))
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = db.scalar(count_query) or 0
        sort_col = {
            "title": Course.title,
            "code": Course.code,
            "category": Course.category,
            "fee_amount": Course.fee_amount,
            "created_at": Course.created_at,
        }.get(sort_by, Course.title)
        order = desc(sort_col) if sort_dir == "desc" else asc(sort_col)
        courses = list(
            db.scalars(
                query.order_by(order, Course.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[CourseService._to_read(db, c) for c in courses],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_course(db: Session, course_id: UUID) -> CourseManageRead:
        course = db.scalar(
            select(Course)
            .options(selectinload(Course.modules))
            .where(Course.id == course_id)
        )
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        return CourseService._to_read(db, course)

    @staticmethod
    def create_course(
        db: Session, body: CourseCreate, actor: User
    ) -> CourseManageRead:
        slug = body.slug or _slugify(body.title)
        code = body.code or next_code(
            db, "CRS", datetime.now(UTC).year, Course.code
        )
        if db.scalar(select(Course.id).where(Course.code == code)):
            raise HTTPException(status_code=409, detail="Course code already exists.")
        if db.scalar(select(Course.id).where(Course.slug == slug)):
            raise HTTPException(status_code=409, detail="Course slug already exists.")

        course = Course(
            code=code,
            slug=slug,
            title=body.title,
            category=body.category,
            short_description=body.short_description,
            description=body.description,
            duration=body.duration,
            eligibility=body.eligibility,
            learning_outcomes=body.learning_outcomes,
            mode=body.mode,
            fee_amount=body.fee_amount,
            currency=body.currency,
            internship_available=body.internship_available,
            is_published=body.is_published,
            status="active",
        )
        db.add(course)
        try:
            db.flush()
            for idx, mod in enumerate(body.modules):
                db.add(
                    CourseModule(
                        course_id=course.id,
                        title=mod.title,
                        description=mod.description,
                        sort_order=mod.sort_order if mod.sort_order else idx,
                    )
                )
            _audit(
                db,
                actor,
                "course.created",
                "course",
                course.id,
                f"Course created: {course.code} - {course.title}",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Course could not be created due to a duplicate code, slug, or module order.",
            ) from exc
        return CourseService.get_course(db, course.id)

    @staticmethod
    def update_course(
        db: Session, course_id: UUID, body: CourseUpdate, actor: User
    ) -> CourseManageRead:
        course = db.scalar(
            select(Course)
            .options(selectinload(Course.modules))
            .where(Course.id == course_id)
        )
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")

        data = body.model_dump(exclude_unset=True)
        modules_data = data.pop("modules", None)

        if "code" in data and data["code"] != course.code:
            if db.scalar(select(Course.id).where(Course.code == data["code"])):
                raise HTTPException(status_code=409, detail="Course code already exists.")
        if "slug" in data and data["slug"] != course.slug:
            if db.scalar(select(Course.id).where(Course.slug == data["slug"])):
                raise HTTPException(status_code=409, detail="Course slug already exists.")
        if data.get("is_published") and course.status == "archived":
            raise HTTPException(
                status_code=409,
                detail="Restore the archived course before publishing it.",
            )

        for field, value in data.items():
            setattr(course, field, value)

        try:
            if modules_data is not None:
                course.modules.clear()
                db.flush()
                for idx, mod in enumerate(modules_data):
                    order = mod.get("sort_order")
                    db.add(
                        CourseModule(
                            course_id=course.id,
                            title=mod["title"],
                            description=mod.get("description"),
                            sort_order=order if order is not None else idx,
                        )
                    )
            _audit(
                db,
                actor,
                "course.updated",
                "course",
                course.id,
                f"Course updated: {course.code}",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Course update violated uniqueness constraints (check module order).",
            ) from exc
        return CourseService.get_course(db, course.id)

    @staticmethod
    def archive_course(db: Session, course_id: UUID, actor: User) -> CourseManageRead:
        course = db.get(Course, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        course.status = "archived"
        course.is_published = False
        _audit(
            db,
            actor,
            "course.archived",
            "course",
            course.id,
            f"Course archived: {course.code}",
        )
        db.commit()
        return CourseService.get_course(db, course.id)

    @staticmethod
    def restore_course(db: Session, course_id: UUID, actor: User) -> CourseManageRead:
        course = db.get(Course, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        course.status = "active"
        _audit(
            db,
            actor,
            "course.restored",
            "course",
            course.id,
            f"Course restored: {course.code}",
        )
        db.commit()
        return CourseService.get_course(db, course.id)

    @staticmethod
    def delete_course(db: Session, course_id: UUID, actor: User) -> None:
        course = db.get(Course, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        has_batches = db.scalar(
            select(Batch.id).where(Batch.course_id == course_id).limit(1)
        )
        if has_batches is not None:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete a course referenced by batches or enrolments. Archive it instead.",
            )
        code = course.code
        db.delete(course)
        _audit(
            db,
            actor,
            "course.deleted",
            "course",
            course_id,
            f"Course deleted: {code}",
        )
        db.commit()


# =====================================================================
# Student Service
# =====================================================================


class StudentService:
    @staticmethod
    def _profile_for_account(db: Session, actor: User) -> StudentProfile | None:
        student = db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == actor.id)
        )
        if student is not None:
            return student

        email = actor.email.strip().lower()
        if not email:
            return None
        matches = list(
            db.scalars(
                select(StudentProfile)
                .where(func.lower(func.trim(StudentProfile.email)) == email)
                .limit(2)
            )
        )
        if not matches:
            return None
        if len(matches) > 1:
            raise HTTPException(
                status_code=409,
                detail="Multiple student profiles match this account email. Contact an administrator to link the correct profile.",
            )

        student = matches[0]
        if student.user_id is not None and student.user_id != actor.id:
            raise HTTPException(
                status_code=409,
                detail="The matching student profile is linked to another account. Contact an administrator.",
            )
        if student.user_id is None:
            student.user_id = actor.id
            _audit(
                db,
                actor,
                "student.account_auto_linked",
                "student",
                student.id,
                "Student profile linked to authenticated account by matching email.",
            )
            try:
                db.commit()
            except IntegrityError as exc:
                db.rollback()
                linked = db.scalar(
                    select(StudentProfile).where(StudentProfile.user_id == actor.id)
                )
                if linked is not None:
                    return linked
                raise HTTPException(
                    status_code=409,
                    detail="The student profile could not be linked automatically. Contact an administrator.",
                ) from exc
        return student

    @staticmethod
    def find_duplicates(
        db: Session,
        full_name: str,
        phone: str,
        exclude_id: UUID | None = None,
    ) -> list[StudentProfile]:
        target_name = _normalize_name(full_name)
        target_digits = _normalize_phone_digits(phone)
        if not target_name or not target_digits:
            return []
        query = select(StudentProfile).where(StudentProfile.is_archived.is_(False))
        if exclude_id is not None:
            query = query.where(StudentProfile.id != exclude_id)
        candidates = db.scalars(query).all()
        return [
            s
            for s in candidates
            if _normalize_name(s.full_name) == target_name
            and _phones_match(s.phone, phone)
        ]

    @staticmethod
    def check_duplicates(
        db: Session, full_name: str, phone: str
    ) -> DuplicateCheckResult:
        matches = StudentService.find_duplicates(db, full_name, phone)
        return DuplicateCheckResult(
            has_duplicates=bool(matches),
            matches=[StudentSummary.model_validate(m) for m in matches],
        )

    @staticmethod
    def list_students(
        db: Session,
        actor: User,
        *,
        search: str | None = None,
        status: str | None = None,
        is_archived: bool | None = False,
        batch_id: UUID | None = None,
        sort_by: str = "joining_date",
        sort_dir: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[StudentProfileRead]:
        query = select(StudentProfile).options(selectinload(StudentProfile.user))
        count_query = select(func.count(StudentProfile.id))
        filters = []

        # Teacher can only see students enrolled in batches assigned to them.
        if Role(actor.role) is Role.TEACHER:
            teacher = db.scalar(
                select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
            )
            if teacher is None:
                return PaginatedResponse(
                    items=[], total=0, page=page, page_size=page_size, total_pages=1
                )
            assigned_student_ids = (
                select(BatchStudent.student_id)
                .join(Batch, Batch.id == BatchStudent.batch_id)
                .where(Batch.teacher_id == teacher.id)
            )
            filters.append(StudentProfile.id.in_(assigned_student_ids))

        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    StudentProfile.full_name.ilike(like),
                    StudentProfile.admission_number.ilike(like),
                    StudentProfile.phone.ilike(like),
                    StudentProfile.email.ilike(like),
                )
            )
        if status:
            filters.append(StudentProfile.status == status)
        if is_archived is not None:
            filters.append(StudentProfile.is_archived.is_(is_archived))
        if batch_id is not None:
            in_batch = select(BatchStudent.student_id).where(
                BatchStudent.batch_id == batch_id
            )
            filters.append(StudentProfile.id.in_(in_batch))

        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = db.scalar(count_query) or 0
        sort_col = {
            "full_name": StudentProfile.full_name,
            "admission_number": StudentProfile.admission_number,
            "joining_date": StudentProfile.joining_date,
            "status": StudentProfile.status,
            "created_at": StudentProfile.created_at,
        }.get(sort_by, StudentProfile.joining_date)
        order = desc(sort_col) if sort_dir == "desc" else asc(sort_col)
        students = list(
            db.scalars(
                query.order_by(order, StudentProfile.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        ids = [s.id for s in students]
        counts: dict[UUID, int] = {}
        if ids:
            rows = db.execute(
                select(BatchStudent.student_id, func.count(BatchStudent.id))
                .where(
                    BatchStudent.student_id.in_(ids),
                    BatchStudent.status == "active",
                )
                .group_by(BatchStudent.student_id)
            ).all()
            counts = {sid: int(cnt) for sid, cnt in rows}
        return PaginatedResponse(
            items=[_student_to_read(s, counts.get(s.id, 0)) for s in students],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def _ensure_teacher_can_view(db: Session, actor: User, student_id: UUID) -> None:
        if Role(actor.role) is not Role.TEACHER:
            return
        teacher = db.scalar(
            select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
        )
        if teacher is None:
            raise HTTPException(
                status_code=403, detail="Teacher profile is not linked to this account."
            )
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
                detail="You can only view students enrolled in your assigned batches.",
            )

    @staticmethod
    def get_student_detail(
        db: Session, student_id: UUID, actor: User
    ) -> StudentProfileDetail:
        StudentService._ensure_teacher_can_view(db, actor, student_id)
        student = db.scalar(
            select(StudentProfile)
            .options(selectinload(StudentProfile.user))
            .where(StudentProfile.id == student_id)
        )
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        enrol_query = (
            select(BatchStudent)
            .options(
                selectinload(BatchStudent.batch).selectinload(Batch.course),
                selectinload(BatchStudent.batch).selectinload(Batch.teacher),
                selectinload(BatchStudent.student),
            )
            .where(BatchStudent.student_id == student_id)
            .order_by(BatchStudent.enrolment_date.desc())
        )
        if Role(actor.role) is Role.TEACHER:
            teacher = db.scalar(
                select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
            )
            if teacher is not None:
                enrol_query = enrol_query.join(
                    Batch, Batch.id == BatchStudent.batch_id
                ).where(Batch.teacher_id == teacher.id)
        enrolments = list(db.scalars(enrol_query))
        active_count = sum(1 for e in enrolments if e.status == "active")
        base = _student_to_read(student, active_count)
        return StudentProfileDetail(
            **base.model_dump(),
            enrolments=[_enrolment_to_read(e) for e in enrolments],
        )

    @staticmethod
    def get_my_profile(db: Session, actor: User) -> StudentProfileDetail:
        student = StudentService._profile_for_account(db, actor)
        if student is None:
            raise HTTPException(
                status_code=404, detail="No student profile is linked to this account."
            )
        return StudentService.get_student_detail(db, student.id, actor)

    @staticmethod
    def update_my_contact(
        db: Session, actor: User, body: StudentSelfContactUpdate
    ) -> StudentProfileDetail:
        student = StudentService._profile_for_account(db, actor)
        if student is None:
            raise HTTPException(
                status_code=404, detail="No student profile is linked to this account."
            )
        update_data = body.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(student, field, value)
        _audit(
            db,
            actor,
            "student.self_contact_updated",
            "student",
            student.id,
            f"Student updated contact fields: {student.admission_number}",
        )
        db.commit()
        return StudentService.get_student_detail(db, student.id, actor)

    @staticmethod
    def get_student_by_admission(
        db: Session, admission_number: str
    ) -> StudentProfileRead:
        normalized = admission_number.strip().upper()
        student = db.scalar(
            select(StudentProfile)
            .options(selectinload(StudentProfile.user))
            .where(StudentProfile.admission_number == normalized)
        )
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        count = (
            db.scalar(
                select(func.count(BatchStudent.id)).where(
                    BatchStudent.student_id == student.id,
                    BatchStudent.status == "active",
                )
            )
            or 0
        )
        return _student_to_read(student, count)

    @staticmethod
    def create_student(
        db: Session, body: StudentProfileCreate, actor: User
    ) -> StudentProfileRead:
        admission_number = body.admission_number or next_code(
            db, "ADM", datetime.now(UTC).year, StudentProfile.admission_number
        )
        if db.scalar(
            select(StudentProfile.id).where(
                StudentProfile.admission_number == admission_number
            )
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Admission number '{admission_number}' already exists.",
            )

        _ensure_user_link_available(db, body.user_id, StudentProfile)

        duplicates = StudentService.find_duplicates(db, body.full_name, body.phone)
        if duplicates:
            if not body.allow_duplicate:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "message": "Potential duplicate student detected (same name and phone).",
                        "matches": [
                            {
                                "id": str(d.id),
                                "admission_number": d.admission_number,
                                "full_name": d.full_name,
                                "phone": d.phone,
                            }
                            for d in duplicates
                        ],
                    },
                )
            if not _is_admin(actor):
                raise HTTPException(
                    status_code=403,
                    detail="Only administrators can override duplicate admission checks.",
                )
            if not body.override_reason:
                raise HTTPException(
                    status_code=422,
                    detail="An override_reason is required when bypassing duplicate checks.",
                )

        student = StudentProfile(
            user_id=body.user_id,
            admission_number=admission_number,
            full_name=body.full_name,
            guardian_name=body.guardian_name,
            date_of_birth=body.date_of_birth,
            phone=body.phone,
            alternate_phone=body.alternate_phone,
            email=str(body.email).lower() if body.email else None,
            address=body.address,
            photo=body.photo,
            emergency_contact_name=body.emergency_contact_name,
            emergency_contact_phone=body.emergency_contact_phone,
            joining_date=body.joining_date,
            status=body.status,
            notes=body.notes,
        )
        db.add(student)
        try:
            db.flush()
            if duplicates and body.allow_duplicate:
                _audit(
                    db,
                    actor,
                    "student.duplicate_override",
                    "student",
                    student.id,
                    f"Duplicate override for {student.admission_number}: {body.override_reason}",
                )
            _audit(
                db,
                actor,
                "student.created",
                "student",
                student.id,
                f"Student registered: {student.admission_number} - {student.full_name}",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Student could not be created (duplicate admission number or linked user).",
            ) from exc
        db.refresh(student)
        return _student_to_read(student, 0)

    @staticmethod
    def update_student(
        db: Session, student_id: UUID, body: StudentProfileUpdate, actor: User
    ) -> StudentProfileRead:
        student = db.get(StudentProfile, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        update_data = body.model_dump(exclude_unset=True)
        if (
            "admission_number" in update_data
            and update_data["admission_number"] != student.admission_number
        ):
            if db.scalar(
                select(StudentProfile.id).where(
                    StudentProfile.admission_number == update_data["admission_number"]
                )
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Admission number already exists.",
                )
        if "user_id" in update_data:
            _ensure_user_link_available(
                db, update_data["user_id"], StudentProfile, exclude_id=student.id
            )
        for field, value in update_data.items():
            setattr(student, field, value)
        _audit(
            db,
            actor,
            "student.updated",
            "student",
            student.id,
            f"Student updated: {student.admission_number}",
        )
        db.commit()
        db.refresh(student)
        count = (
            db.scalar(
                select(func.count(BatchStudent.id)).where(
                    BatchStudent.student_id == student.id,
                    BatchStudent.status == "active",
                )
            )
            or 0
        )
        return _student_to_read(student, count)

    @staticmethod
    def archive_student(
        db: Session, student_id: UUID, actor: User, reason: str | None = None
    ) -> StudentProfileRead:
        student = db.get(StudentProfile, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        student.is_archived = True
        student.archived_at = datetime.now(UTC)
        student.archived_reason = reason
        _audit(
            db,
            actor,
            "student.archived",
            "student",
            student.id,
            f"Student archived: {student.admission_number}",
        )
        db.commit()
        db.refresh(student)
        count = (
            db.scalar(
                select(func.count(BatchStudent.id)).where(
                    BatchStudent.student_id == student.id,
                    BatchStudent.status == "active",
                )
            )
            or 0
        )
        return _student_to_read(student, count)

    @staticmethod
    def restore_student(
        db: Session, student_id: UUID, actor: User
    ) -> StudentProfileRead:
        student = db.get(StudentProfile, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        student.is_archived = False
        student.archived_at = None
        student.archived_reason = None
        _audit(
            db,
            actor,
            "student.restored",
            "student",
            student.id,
            f"Student restored: {student.admission_number}",
        )
        db.commit()
        db.refresh(student)
        count = (
            db.scalar(
                select(func.count(BatchStudent.id)).where(
                    BatchStudent.student_id == student.id,
                    BatchStudent.status == "active",
                )
            )
            or 0
        )
        return _student_to_read(student, count)

    @staticmethod
    def delete_student(db: Session, student_id: UUID, actor: User) -> None:
        student = db.get(StudentProfile, student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        has_enrolments = db.scalar(
            select(BatchStudent.id)
            .where(BatchStudent.student_id == student_id)
            .limit(1)
        )
        if has_enrolments is not None:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete a student with existing enrolments. Archive the student instead.",
            )
        adm = student.admission_number
        db.delete(student)
        _audit(
            db,
            actor,
            "student.deleted",
            "student",
            student_id,
            f"Student deleted: {adm}",
        )
        db.commit()


# =====================================================================
# Teacher Service
# =====================================================================


class TeacherService:
    @staticmethod
    def list_teachers(
        db: Session,
        *,
        search: str | None = None,
        employment_status: str | None = None,
        is_archived: bool | None = False,
        sort_by: str = "full_name",
        sort_dir: str = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[TeacherProfileRead]:
        query = select(TeacherProfile).options(selectinload(TeacherProfile.user))
        count_query = select(func.count(TeacherProfile.id))
        filters = []
        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    TeacherProfile.full_name.ilike(like),
                    TeacherProfile.employee_code.ilike(like),
                    TeacherProfile.phone.ilike(like),
                    TeacherProfile.designation.ilike(like),
                    TeacherProfile.specialization.ilike(like),
                )
            )
        if employment_status:
            filters.append(TeacherProfile.employment_status == employment_status)
        if is_archived is not None:
            filters.append(TeacherProfile.is_archived.is_(is_archived))
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)
        total = db.scalar(count_query) or 0
        sort_col = {
            "full_name": TeacherProfile.full_name,
            "employee_code": TeacherProfile.employee_code,
            "joining_date": TeacherProfile.joining_date,
            "employment_status": TeacherProfile.employment_status,
        }.get(sort_by, TeacherProfile.full_name)
        order = desc(sort_col) if sort_dir == "desc" else asc(sort_col)
        teachers = list(
            db.scalars(
                query.order_by(order, TeacherProfile.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        ids = [t.id for t in teachers]
        counts: dict[UUID, int] = {}
        if ids:
            rows = db.execute(
                select(Batch.teacher_id, func.count(Batch.id))
                .where(Batch.teacher_id.in_(ids), Batch.status != "archived")
                .group_by(Batch.teacher_id)
            ).all()
            counts = {tid: int(cnt) for tid, cnt in rows if tid is not None}
        return PaginatedResponse(
            items=[_teacher_to_read(t, counts.get(t.id, 0)) for t in teachers],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_teacher_detail(db: Session, teacher_id: UUID) -> TeacherProfileDetail:
        teacher = db.scalar(
            select(TeacherProfile)
            .options(selectinload(TeacherProfile.user))
            .where(TeacherProfile.id == teacher_id)
        )
        if teacher is None:
            raise HTTPException(status_code=404, detail="Teacher profile not found.")
        batches = list(
            db.scalars(
                select(Batch)
                .options(selectinload(Batch.course), selectinload(Batch.teacher))
                .where(Batch.teacher_id == teacher_id)
                .order_by(Batch.code)
            )
        )
        base = _teacher_to_read(
            teacher, sum(1 for b in batches if b.status != "archived")
        )
        return TeacherProfileDetail(
            **base.model_dump(),
            batches=[_batch_to_read(db, b) for b in batches],
        )

    @staticmethod
    def get_my_profile(db: Session, actor: User) -> TeacherProfileDetail:
        teacher = db.scalar(
            select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
        )
        if teacher is None:
            raise HTTPException(
                status_code=404, detail="No teacher profile is linked to this account."
            )
        return TeacherService.get_teacher_detail(db, teacher.id)

    @staticmethod
    def create_teacher(
        db: Session, body: TeacherProfileCreate, actor: User
    ) -> TeacherProfileRead:
        employee_code = body.employee_code or next_code(
            db, "TCH", datetime.now(UTC).year, TeacherProfile.employee_code
        )
        if db.scalar(
            select(TeacherProfile.id).where(
                TeacherProfile.employee_code == employee_code
            )
        ):
            raise HTTPException(
                status_code=409, detail="Employee code already exists."
            )
        _ensure_user_link_available(db, body.user_id, TeacherProfile)
        teacher = TeacherProfile(
            user_id=body.user_id,
            employee_code=employee_code,
            full_name=body.full_name,
            phone=body.phone,
            alternate_phone=body.alternate_phone,
            email=str(body.email).lower() if body.email else None,
            designation=body.designation,
            specialization=body.specialization,
            joining_date=body.joining_date,
            employment_status=body.employment_status,
            address=body.address,
            notes=body.notes,
        )
        db.add(teacher)
        try:
            db.flush()
            _audit(
                db,
                actor,
                "teacher.created",
                "teacher",
                teacher.id,
                f"Teacher created: {teacher.full_name}",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Teacher could not be created due to a duplicate employee code or linked user.",
            ) from exc
        db.refresh(teacher)
        return _teacher_to_read(teacher, 0)

    @staticmethod
    def update_teacher(
        db: Session, teacher_id: UUID, body: TeacherProfileUpdate, actor: User
    ) -> TeacherProfileRead:
        teacher = db.get(TeacherProfile, teacher_id)
        if teacher is None:
            raise HTTPException(status_code=404, detail="Teacher profile not found.")
        data = body.model_dump(exclude_unset=True)
        if (
            "employee_code" in data
            and data["employee_code"]
            and data["employee_code"] != teacher.employee_code
        ):
            if db.scalar(
                select(TeacherProfile.id).where(
                    TeacherProfile.employee_code == data["employee_code"]
                )
            ):
                raise HTTPException(
                    status_code=409, detail="Employee code already exists."
                )
        if "user_id" in data:
            _ensure_user_link_available(
                db, data["user_id"], TeacherProfile, exclude_id=teacher.id
            )
        for field, value in data.items():
            setattr(teacher, field, value)
        _audit(
            db,
            actor,
            "teacher.updated",
            "teacher",
            teacher.id,
            f"Teacher updated: {teacher.full_name}",
        )
        db.commit()
        db.refresh(teacher)
        count = (
            db.scalar(
                select(func.count(Batch.id)).where(
                    Batch.teacher_id == teacher.id, Batch.status != "archived"
                )
            )
            or 0
        )
        return _teacher_to_read(teacher, count)

    @staticmethod
    def archive_teacher(
        db: Session, teacher_id: UUID, actor: User
    ) -> TeacherProfileRead:
        teacher = db.get(TeacherProfile, teacher_id)
        if teacher is None:
            raise HTTPException(status_code=404, detail="Teacher profile not found.")
        teacher.is_archived = True
        teacher.employment_status = "inactive"
        teacher.archived_at = datetime.now(UTC)
        _audit(
            db,
            actor,
            "teacher.archived",
            "teacher",
            teacher.id,
            f"Teacher archived: {teacher.full_name}",
        )
        db.commit()
        db.refresh(teacher)
        return _teacher_to_read(teacher, 0)

    @staticmethod
    def restore_teacher(
        db: Session, teacher_id: UUID, actor: User
    ) -> TeacherProfileRead:
        teacher = db.get(TeacherProfile, teacher_id)
        if teacher is None:
            raise HTTPException(status_code=404, detail="Teacher profile not found.")
        teacher.is_archived = False
        teacher.employment_status = "active"
        teacher.archived_at = None
        _audit(
            db,
            actor,
            "teacher.restored",
            "teacher",
            teacher.id,
            f"Teacher restored: {teacher.full_name}",
        )
        db.commit()
        db.refresh(teacher)
        count = (
            db.scalar(
                select(func.count(Batch.id)).where(
                    Batch.teacher_id == teacher.id, Batch.status != "archived"
                )
            )
            or 0
        )
        return _teacher_to_read(teacher, count)

    @staticmethod
    def delete_teacher(db: Session, teacher_id: UUID, actor: User) -> None:
        teacher = db.get(TeacherProfile, teacher_id)
        if teacher is None:
            raise HTTPException(status_code=404, detail="Teacher profile not found.")
        assigned = db.scalar(
            select(Batch.id).where(Batch.teacher_id == teacher_id).limit(1)
        )
        if assigned is not None:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete a teacher assigned to batches. Archive the teacher instead.",
            )
        name = teacher.full_name
        db.delete(teacher)
        _audit(
            db,
            actor,
            "teacher.deleted",
            "teacher",
            teacher_id,
            f"Teacher deleted: {name}",
        )
        db.commit()


# =====================================================================
# Staff Service
# =====================================================================


class StaffService:
    @staticmethod
    def list_staff(
        db: Session,
        *,
        search: str | None = None,
        department: str | None = None,
        employment_status: str | None = None,
        is_archived: bool | None = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[StaffProfileRead]:
        query = select(StaffProfile).options(selectinload(StaffProfile.user))
        count_query = select(func.count(StaffProfile.id))
        filters = []
        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    StaffProfile.full_name.ilike(like),
                    StaffProfile.employee_code.ilike(like),
                    StaffProfile.phone.ilike(like),
                    StaffProfile.designation.ilike(like),
                    StaffProfile.department.ilike(like),
                )
            )
        if department:
            filters.append(func.lower(StaffProfile.department) == department.strip().lower())
        if employment_status:
            filters.append(StaffProfile.employment_status == employment_status)
        if is_archived is not None:
            filters.append(StaffProfile.is_archived.is_(is_archived))
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)
        total = db.scalar(count_query) or 0
        staff = list(
            db.scalars(
                query.order_by(StaffProfile.full_name, StaffProfile.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[StaffProfileRead.model_validate(s) for s in staff],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_staff(db: Session, staff_id: UUID) -> StaffProfileRead:
        staff = db.scalar(
            select(StaffProfile)
            .options(selectinload(StaffProfile.user))
            .where(StaffProfile.id == staff_id)
        )
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff profile not found.")
        return StaffProfileRead.model_validate(staff)

    @staticmethod
    def create_staff(
        db: Session, body: StaffProfileCreate, actor: User
    ) -> StaffProfileRead:
        employee_code = body.employee_code or next_code(
            db, "STF", datetime.now(UTC).year, StaffProfile.employee_code
        )
        if db.scalar(
            select(StaffProfile.id).where(
                StaffProfile.employee_code == employee_code
            )
        ):
            raise HTTPException(
                status_code=409, detail="Employee code already exists."
            )
        _ensure_user_link_available(db, body.user_id, StaffProfile)
        staff = StaffProfile(
            user_id=body.user_id,
            employee_code=employee_code,
            full_name=body.full_name,
            phone=body.phone,
            email=str(body.email).lower() if body.email else None,
            designation=body.designation,
            department=body.department,
            joining_date=body.joining_date,
            employment_status=body.employment_status,
            address=body.address,
            notes=body.notes,
        )
        db.add(staff)
        try:
            db.flush()
            _audit(
                db,
                actor,
                "staff.created",
                "staff",
                staff.id,
                f"Staff created: {staff.full_name}",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Staff profile could not be created due to a duplicate employee code or linked user.",
            ) from exc
        db.refresh(staff)
        return StaffProfileRead.model_validate(staff)

    @staticmethod
    def update_staff(
        db: Session, staff_id: UUID, body: StaffProfileUpdate, actor: User
    ) -> StaffProfileRead:
        staff = db.get(StaffProfile, staff_id)
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff profile not found.")
        data = body.model_dump(exclude_unset=True)
        if (
            "employee_code" in data
            and data["employee_code"]
            and data["employee_code"] != staff.employee_code
        ):
            if db.scalar(
                select(StaffProfile.id).where(
                    StaffProfile.employee_code == data["employee_code"]
                )
            ):
                raise HTTPException(
                    status_code=409, detail="Employee code already exists."
                )
        if "user_id" in data:
            _ensure_user_link_available(
                db, data["user_id"], StaffProfile, exclude_id=staff.id
            )
        for field, value in data.items():
            setattr(staff, field, value)
        _audit(
            db,
            actor,
            "staff.updated",
            "staff",
            staff.id,
            f"Staff updated: {staff.full_name}",
        )
        db.commit()
        db.refresh(staff)
        return StaffProfileRead.model_validate(staff)

    @staticmethod
    def archive_staff(db: Session, staff_id: UUID, actor: User) -> StaffProfileRead:
        staff = db.get(StaffProfile, staff_id)
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff profile not found.")
        staff.is_archived = True
        staff.employment_status = "inactive"
        staff.archived_at = datetime.now(UTC)
        _audit(
            db,
            actor,
            "staff.archived",
            "staff",
            staff.id,
            f"Staff archived: {staff.full_name}",
        )
        db.commit()
        db.refresh(staff)
        return StaffProfileRead.model_validate(staff)

    @staticmethod
    def restore_staff(db: Session, staff_id: UUID, actor: User) -> StaffProfileRead:
        staff = db.get(StaffProfile, staff_id)
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff profile not found.")
        staff.is_archived = False
        staff.employment_status = "active"
        staff.archived_at = None
        _audit(
            db,
            actor,
            "staff.restored",
            "staff",
            staff.id,
            f"Staff restored: {staff.full_name}",
        )
        db.commit()
        db.refresh(staff)
        return StaffProfileRead.model_validate(staff)

    @staticmethod
    def delete_staff(db: Session, staff_id: UUID, actor: User) -> None:
        staff = db.get(StaffProfile, staff_id)
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff profile not found.")
        name = staff.full_name
        db.delete(staff)
        _audit(
            db,
            actor,
            "staff.deleted",
            "staff",
            staff_id,
            f"Staff deleted: {name}",
        )
        db.commit()


# =====================================================================
# Batch Service
# =====================================================================


class BatchService:
    @staticmethod
    def list_batches(
        db: Session,
        actor: User,
        *,
        search: str | None = None,
        course_id: UUID | None = None,
        teacher_id: UUID | None = None,
        status: str | None = None,
        include_archived: bool = False,
        sort_by: str = "code",
        sort_dir: str = "asc",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[BatchRead]:
        query = select(Batch).options(
            selectinload(Batch.course), selectinload(Batch.teacher)
        )
        count_query = select(func.count(Batch.id))
        filters = []

        if Role(actor.role) is Role.TEACHER:
            teacher = db.scalar(
                select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
            )
            if teacher is None:
                return PaginatedResponse(
                    items=[], total=0, page=page, page_size=page_size, total_pages=1
                )
            filters.append(Batch.teacher_id == teacher.id)
        elif teacher_id is not None:
            filters.append(Batch.teacher_id == teacher_id)

        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    Batch.code.ilike(like),
                    Batch.name.ilike(like),
                    Batch.classroom.ilike(like),
                )
            )
        if course_id is not None:
            filters.append(Batch.course_id == course_id)
        if status:
            filters.append(Batch.status == status)
        elif not include_archived:
            filters.append(Batch.status != "archived")

        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)
        total = db.scalar(count_query) or 0
        sort_col = {
            "code": Batch.code,
            "name": Batch.name,
            "start_date": Batch.start_date,
            "status": Batch.status,
            "capacity": Batch.capacity,
        }.get(sort_by, Batch.code)
        order = desc(sort_col) if sort_dir == "desc" else asc(sort_col)
        batches = list(
            db.scalars(
                query.order_by(order, Batch.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        ids = [b.id for b in batches]
        counts: dict[UUID, int] = {}
        if ids:
            rows = db.execute(
                select(BatchStudent.batch_id, func.count(BatchStudent.id))
                .where(
                    BatchStudent.batch_id.in_(ids),
                    BatchStudent.status == "active",
                )
                .group_by(BatchStudent.batch_id)
            ).all()
            counts = {bid: int(cnt) for bid, cnt in rows}
        return PaginatedResponse(
            items=[_batch_to_read(db, b, counts.get(b.id, 0)) for b in batches],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_batch(db: Session, batch_id: UUID, actor: User) -> BatchRead:
        batch = db.scalar(
            select(Batch)
            .options(selectinload(Batch.course), selectinload(Batch.teacher))
            .where(Batch.id == batch_id)
        )
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if Role(actor.role) is Role.TEACHER:
            teacher = db.scalar(
                select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
            )
            if teacher is None or batch.teacher_id != teacher.id:
                raise HTTPException(
                    status_code=403,
                    detail="You can only view batches assigned to you.",
                )
        return _batch_to_read(db, batch)

    @staticmethod
    def create_batch(db: Session, body: BatchCreate, actor: User) -> BatchRead:
        course = db.get(Course, body.course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")
        if course.status == "archived":
            raise HTTPException(
                status_code=409,
                detail="Cannot create a batch for an archived course.",
            )
        if body.teacher_id is not None:
            teacher = db.get(TeacherProfile, body.teacher_id)
            if teacher is None:
                raise HTTPException(status_code=404, detail="Teacher not found.")
            if teacher.is_archived:
                raise HTTPException(
                    status_code=409,
                    detail="Cannot assign an archived teacher to a batch.",
                )
        code = body.code or next_code(
            db, "BAT", datetime.now(UTC).year, Batch.code
        )
        if db.scalar(select(Batch.id).where(Batch.code == code)):
            raise HTTPException(status_code=409, detail="Batch code already exists.")

        batch = Batch(
            code=code,
            name=body.name,
            course_id=body.course_id,
            teacher_id=body.teacher_id,
            start_date=body.start_date,
            end_date=body.end_date,
            schedule=body.schedule,
            capacity=body.capacity,
            classroom=body.classroom,
            status=body.status,
        )
        db.add(batch)
        try:
            db.flush()
            _audit(
                db,
                actor,
                "batch.created",
                "batch",
                batch.id,
                f"Batch created: {batch.code} - {batch.name}",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Batch could not be created due to a duplicate code.",
            ) from exc
        return BatchService.get_batch(db, batch.id, actor)

    @staticmethod
    def update_batch(
        db: Session, batch_id: UUID, body: BatchUpdate, actor: User
    ) -> BatchRead:
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        data = body.model_dump(exclude_unset=True)
        if "code" in data and data["code"] != batch.code:
            if db.scalar(select(Batch.id).where(Batch.code == data["code"])):
                raise HTTPException(status_code=409, detail="Batch code already exists.")
        new_start = data.get("start_date", batch.start_date)
        new_end = data.get("end_date", batch.end_date)
        if new_end < new_start:
            raise HTTPException(
                status_code=422, detail="end_date must be on or after start_date."
            )
        if "teacher_id" in data and data["teacher_id"] is not None:
            teacher = db.get(TeacherProfile, data["teacher_id"])
            if teacher is None:
                raise HTTPException(status_code=404, detail="Teacher not found.")
            if teacher.is_archived:
                raise HTTPException(
                    status_code=409,
                    detail="Cannot assign an archived teacher to a batch.",
                )
        if "capacity" in data and data["capacity"] is not None:
            enrolled = _active_enrolled_count(db, batch.id)
            if data["capacity"] < enrolled:
                raise HTTPException(
                    status_code=409,
                    detail=f"Capacity cannot be less than currently active enrolled students ({enrolled}).",
                )
        for field, value in data.items():
            setattr(batch, field, value)
        _audit(
            db,
            actor,
            "batch.updated",
            "batch",
            batch.id,
            f"Batch updated: {batch.code}",
        )
        db.commit()
        return BatchService.get_batch(db, batch.id, actor)

    @staticmethod
    def archive_batch(db: Session, batch_id: UUID, actor: User) -> BatchRead:
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        batch.status = "archived"
        _audit(
            db,
            actor,
            "batch.archived",
            "batch",
            batch.id,
            f"Batch archived: {batch.code}",
        )
        db.commit()
        return BatchService.get_batch(db, batch.id, actor)

    @staticmethod
    def restore_batch(db: Session, batch_id: UUID, actor: User) -> BatchRead:
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        course = db.get(Course, batch.course_id)
        if course is not None and course.status == "archived":
            raise HTTPException(
                status_code=409,
                detail="Restore the parent course before restoring this batch.",
            )
        batch.status = "active"
        _audit(
            db,
            actor,
            "batch.restored",
            "batch",
            batch.id,
            f"Batch restored: {batch.code}",
        )
        db.commit()
        return BatchService.get_batch(db, batch.id, actor)

    @staticmethod
    def delete_batch(db: Session, batch_id: UUID, actor: User) -> None:
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        existing = db.scalar(
            select(BatchStudent.id).where(BatchStudent.batch_id == batch_id).limit(1)
        )
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete a batch with existing enrolments. Archive it instead.",
            )
        code = batch.code
        db.delete(batch)
        _audit(
            db,
            actor,
            "batch.deleted",
            "batch",
            batch_id,
            f"Batch deleted: {code}",
        )
        db.commit()


# =====================================================================
# Enrolment Service
# =====================================================================


class EnrolmentService:
    @staticmethod
    def _load_enrolment(db: Session, enrolment_id: UUID) -> BatchStudent | None:
        return db.scalar(
            select(BatchStudent)
            .options(
                selectinload(BatchStudent.batch).selectinload(Batch.course),
                selectinload(BatchStudent.batch).selectinload(Batch.teacher),
                selectinload(BatchStudent.student),
            )
            .where(BatchStudent.id == enrolment_id)
        )

    @staticmethod
    def list_enrolments(
        db: Session,
        actor: User,
        *,
        student_id: UUID | None = None,
        batch_id: UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[BatchStudentRead]:
        query = select(BatchStudent).options(
            selectinload(BatchStudent.batch).selectinload(Batch.course),
            selectinload(BatchStudent.batch).selectinload(Batch.teacher),
            selectinload(BatchStudent.student),
        )
        count_query = select(func.count(BatchStudent.id))
        filters = []

        role = Role(actor.role)
        if role is Role.STUDENT:
            profile = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if profile is None:
                return PaginatedResponse(
                    items=[], total=0, page=page, page_size=page_size, total_pages=1
                )
            filters.append(BatchStudent.student_id == profile.id)
        elif role is Role.TEACHER:
            teacher = db.scalar(
                select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
            )
            if teacher is None:
                return PaginatedResponse(
                    items=[], total=0, page=page, page_size=page_size, total_pages=1
                )
            assigned_batch_ids = select(Batch.id).where(Batch.teacher_id == teacher.id)
            filters.append(BatchStudent.batch_id.in_(assigned_batch_ids))

        if student_id is not None:
            if role is Role.STUDENT:
                profile = db.scalar(
                    select(StudentProfile).where(StudentProfile.user_id == actor.id)
                )
                if profile is None or profile.id != student_id:
                    raise HTTPException(
                        status_code=403,
                        detail="You can only view your own enrolments.",
                    )
            filters.append(BatchStudent.student_id == student_id)
        if batch_id is not None:
            filters.append(BatchStudent.batch_id == batch_id)
        if status:
            filters.append(BatchStudent.status == status)

        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = db.scalar(count_query) or 0
        enrolments = list(
            db.scalars(
                query.order_by(BatchStudent.enrolment_date.desc(), BatchStudent.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[_enrolment_to_read(e) for e in enrolments],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def get_enrolment(
        db: Session, enrolment_id: UUID, actor: User
    ) -> BatchStudentRead:
        enrolment = EnrolmentService._load_enrolment(db, enrolment_id)
        if enrolment is None:
            raise HTTPException(status_code=404, detail="Enrolment not found.")
        role = Role(actor.role)
        if role is Role.STUDENT:
            profile = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if profile is None or enrolment.student_id != profile.id:
                raise HTTPException(
                    status_code=403, detail="You can only view your own enrolments."
                )
        elif role is Role.TEACHER:
            teacher = db.scalar(
                select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
            )
            if teacher is None or enrolment.batch.teacher_id != teacher.id:
                raise HTTPException(
                    status_code=403,
                    detail="You can only view enrolments for your assigned batches.",
                )
        return _enrolment_to_read(enrolment)

    @staticmethod
    def check_batch_capacity(
        db: Session, batch_id: UUID, actor: User
    ) -> BatchCapacityInfo:
        batch = db.get(Batch, batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if Role(actor.role) is Role.TEACHER:
            teacher = db.scalar(
                select(TeacherProfile).where(TeacherProfile.user_id == actor.id)
            )
            if teacher is None or batch.teacher_id != teacher.id:
                raise HTTPException(
                    status_code=403,
                    detail="You can only view capacity for your assigned batches.",
                )
        current = _active_enrolled_count(db, batch_id)
        return BatchCapacityInfo(
            batch_id=batch.id,
            batch_code=batch.code,
            capacity=batch.capacity,
            current_enrolled=current,
            available_slots=max(0, batch.capacity - current),
            at_capacity=current >= batch.capacity,
        )

    @staticmethod
    def _enforce_capacity(
        db: Session,
        batch: Batch,
        *,
        capacity_override: bool,
        override_reason: str | None,
        actor: User,
    ) -> bool:
        current = _active_enrolled_count(db, batch.id)
        if current < batch.capacity:
            return False
        if not capacity_override:
            raise HTTPException(
                status_code=409,
                detail=f"Batch '{batch.code}' is at full capacity ({batch.capacity}). Authorized override required.",
            )
        if not _is_admin(actor):
            raise HTTPException(
                status_code=403,
                detail="Only administrators can override batch capacity.",
            )
        if not override_reason:
            raise HTTPException(
                status_code=422,
                detail="A capacity_override_reason is required when exceeding batch capacity.",
            )
        return True

    @staticmethod
    def enrol_student(
        db: Session, body: EnrolmentCreate, actor: User
    ) -> BatchStudentRead:
        batch = db.scalar(
            select(Batch)
            .options(selectinload(Batch.course))
            .where(Batch.id == body.batch_id)
        )
        if batch is None:
            raise HTTPException(status_code=404, detail="Batch not found.")
        if batch.status not in {"active", "planned"}:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot enrol into a batch with status '{batch.status}'.",
            )
        if batch.course and batch.course.status == "archived":
            raise HTTPException(
                status_code=409,
                detail="Cannot enrol into a batch belonging to an archived course.",
            )

        student = db.get(StudentProfile, body.student_id)
        if student is None:
            raise HTTPException(status_code=404, detail="Student profile not found.")
        if student.is_archived:
            raise HTTPException(
                status_code=409, detail="Cannot enrol an archived student."
            )

        existing = db.scalar(
            select(BatchStudent.id).where(
                BatchStudent.batch_id == body.batch_id,
                BatchStudent.student_id == body.student_id,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail="Student is already enrolled in this batch.",
            )

        override_used = False
        if body.status == "active":
            override_used = EnrolmentService._enforce_capacity(
                db,
                batch,
                capacity_override=body.capacity_override,
                override_reason=body.capacity_override_reason,
                actor=actor,
            )

        agreed_fee = body.agreed_fee
        if (
            agreed_fee == Decimal("0.00")
            and "agreed_fee" not in body.model_fields_set
            and batch.course
            and batch.course.fee_amount is not None
        ):
            agreed_fee = batch.course.fee_amount

        enrolment = BatchStudent(
            batch_id=body.batch_id,
            student_id=body.student_id,
            enrolment_date=body.enrolment_date or date.today(),
            status=body.status,
            agreed_fee=agreed_fee,
            discount_amount=body.discount_amount,
            capacity_override=override_used,
            capacity_override_reason=(
                body.capacity_override_reason if override_used else None
            ),
            enrolled_by_id=actor.id,
            notes=body.notes,
        )
        db.add(enrolment)
        db.flush()
        if override_used:
            _audit(
                db,
                actor,
                "enrolment.capacity_override",
                "enrolment",
                enrolment.id,
                f"Capacity override for {student.admission_number} in {batch.code}: {body.capacity_override_reason}",
            )
        _audit(
            db,
            actor,
            "enrolment.created",
            "enrolment",
            enrolment.id,
            f"Student {student.admission_number} enrolled in batch {batch.code}",
        )
        db.commit()
        loaded = EnrolmentService._load_enrolment(db, enrolment.id)
        assert loaded is not None
        return _enrolment_to_read(loaded)

    @staticmethod
    def update_enrolment(
        db: Session, enrolment_id: UUID, body: EnrolmentUpdate, actor: User
    ) -> BatchStudentRead:
        enrolment = db.scalar(
            select(BatchStudent)
            .options(selectinload(BatchStudent.batch), selectinload(BatchStudent.student))
            .where(BatchStudent.id == enrolment_id)
        )
        if enrolment is None:
            raise HTTPException(status_code=404, detail="Enrolment not found.")
        data = body.model_dump(exclude_unset=True)
        override_flag = data.pop("capacity_override", False)
        override_reason = data.pop("capacity_override_reason", None)

        new_fee = data.get("agreed_fee", enrolment.agreed_fee)
        new_discount = data.get("discount_amount", enrolment.discount_amount)
        if new_discount > new_fee:
            raise HTTPException(
                status_code=422, detail="discount_amount cannot exceed agreed_fee."
            )

        if data.get("status") == "active" and enrolment.status != "active":
            if enrolment.batch.status not in {"active", "planned"}:
                raise HTTPException(
                    status_code=409,
                    detail=f"Cannot reactivate enrolment in a batch with status '{enrolment.batch.status}'.",
                )
            override_used = EnrolmentService._enforce_capacity(
                db,
                enrolment.batch,
                capacity_override=override_flag,
                override_reason=override_reason,
                actor=actor,
            )
            if override_used:
                enrolment.capacity_override = True
                enrolment.capacity_override_reason = override_reason
                _audit(
                    db,
                    actor,
                    "enrolment.capacity_override",
                    "enrolment",
                    enrolment.id,
                    f"Capacity override on reactivation for {enrolment.student.admission_number} in {enrolment.batch.code}: {override_reason}",
                )

        for field, value in data.items():
            setattr(enrolment, field, value)
        _audit(
            db,
            actor,
            "enrolment.updated",
            "enrolment",
            enrolment.id,
            f"Enrolment updated: {enrolment.student.admission_number} in {enrolment.batch.code}",
        )
        db.commit()
        loaded = EnrolmentService._load_enrolment(db, enrolment.id)
        assert loaded is not None
        return _enrolment_to_read(loaded)

    @staticmethod
    def withdraw_enrolment(
        db: Session, enrolment_id: UUID, actor: User
    ) -> BatchStudentRead:
        enrolment = db.scalar(
            select(BatchStudent)
            .options(selectinload(BatchStudent.batch), selectinload(BatchStudent.student))
            .where(BatchStudent.id == enrolment_id)
        )
        if enrolment is None:
            raise HTTPException(status_code=404, detail="Enrolment not found.")
        enrolment.status = "withdrawn"
        _audit(
            db,
            actor,
            "enrolment.withdrawn",
            "enrolment",
            enrolment.id,
            f"Student {enrolment.student.admission_number} withdrawn from batch {enrolment.batch.code}",
        )
        db.commit()
        loaded = EnrolmentService._load_enrolment(db, enrolment.id)
        assert loaded is not None
        return _enrolment_to_read(loaded)
