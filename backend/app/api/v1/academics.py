"""Phase 6 REST API routers: courses, batches, students, enrolments, teachers, and staff."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import DbSession, require_roles
from app.models import Role, User
from app.schemas.student import (
    ArchiveRequest,
    BatchCapacityInfo,
    BatchCreate,
    BatchRead,
    BatchStudentRead,
    BatchUpdate,
    CourseCreate,
    CourseManageRead,
    CourseMode,
    CourseStatus,
    CourseUpdate,
    DuplicateCheckResult,
    EmploymentStatus,
    EnrolmentCreate,
    EnrolmentStatus,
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
    StudentStatus,
    TeacherProfileCreate,
    TeacherProfileDetail,
    TeacherProfileRead,
    TeacherProfileUpdate,
    BatchStatus,
)
from app.services.academics_service import (
    BatchService,
    CourseService,
    EnrolmentService,
    StaffService,
    StudentService,
    TeacherService,
)

AdminActor = Annotated[User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN))]
AdmissionsActor = Annotated[
    User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN, Role.ACCOUNTANT))
]
StaffReadActor = Annotated[
    User,
    Depends(
        require_roles(Role.SUPER_ADMIN, Role.ADMIN, Role.ACCOUNTANT, Role.TEACHER)
    ),
]
EnrolmentReadActor = Annotated[
    User,
    Depends(
        require_roles(
            Role.SUPER_ADMIN,
            Role.ADMIN,
            Role.ACCOUNTANT,
            Role.TEACHER,
            Role.STUDENT,
        )
    ),
]
StudentActor = Annotated[
    User,
    Depends(
        require_roles(
            Role.STUDENT,
            Role.TEACHER,
            Role.ACCOUNTANT,
            Role.ADMIN,
            Role.SUPER_ADMIN,
        )
    ),
]
TeacherSelfActor = Annotated[User, Depends(require_roles(Role.TEACHER))]

# =====================================================================
# Courses
# =====================================================================

courses_router = APIRouter(prefix="/courses", tags=["courses"])


@courses_router.get("", response_model=PaginatedResponse[CourseManageRead])
def list_courses(
    db: DbSession,
    _: StaffReadActor,
    search: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    mode: CourseMode | None = None,
    status: CourseStatus | None = None,
    is_published: bool | None = None,
    sort_by: Literal["title", "code", "category", "fee_amount", "created_at"] = "title",
    sort_dir: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[CourseManageRead]:
    return CourseService.list_courses(
        db,
        search=search,
        category=category,
        mode=mode,
        status=status,
        is_published=is_published,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@courses_router.get("/{course_id}", response_model=CourseManageRead)
def get_course(
    course_id: UUID,
    db: DbSession,
    _: StaffReadActor,
) -> CourseManageRead:
    return CourseService.get_course(db, course_id)


@courses_router.post("", response_model=CourseManageRead, status_code=201)
def create_course(
    body: CourseCreate,
    db: DbSession,
    actor: AdminActor,
) -> CourseManageRead:
    return CourseService.create_course(db, body, actor)


@courses_router.patch("/{course_id}", response_model=CourseManageRead)
def update_course(
    course_id: UUID,
    body: CourseUpdate,
    db: DbSession,
    actor: AdminActor,
) -> CourseManageRead:
    return CourseService.update_course(db, course_id, body, actor)


@courses_router.post("/{course_id}/archive", response_model=CourseManageRead)
def archive_course(
    course_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> CourseManageRead:
    return CourseService.archive_course(db, course_id, actor)


@courses_router.post("/{course_id}/restore", response_model=CourseManageRead)
def restore_course(
    course_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> CourseManageRead:
    return CourseService.restore_course(db, course_id, actor)


@courses_router.delete("/{course_id}", status_code=204)
def delete_course(
    course_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> None:
    CourseService.delete_course(db, course_id, actor)


# =====================================================================
# Students
# =====================================================================

students_router = APIRouter(prefix="/students", tags=["students"])


@students_router.get("/me", response_model=StudentProfileDetail)
def get_my_student_profile(
    db: DbSession,
    actor: StudentActor,
) -> StudentProfileDetail:
    return StudentService.get_my_profile(db, actor)


@students_router.patch("/me", response_model=StudentProfileDetail)
def update_my_student_contact(
    body: StudentSelfContactUpdate,
    db: DbSession,
    actor: StudentActor,
) -> StudentProfileDetail:
    return StudentService.update_my_contact(db, actor, body)


@students_router.get("/check-duplicates", response_model=DuplicateCheckResult)
def check_duplicate_students(
    db: DbSession,
    _: AdmissionsActor,
    full_name: Annotated[str, Query(min_length=2, max_length=160)],
    phone: Annotated[str, Query(min_length=7, max_length=32)],
) -> DuplicateCheckResult:
    return StudentService.check_duplicates(db, full_name, phone)


@students_router.get(
    "/by-admission/{admission_number}", response_model=StudentProfileRead
)
def get_student_by_admission(
    admission_number: str,
    db: DbSession,
    _: AdmissionsActor,
) -> StudentProfileRead:
    return StudentService.get_student_by_admission(db, admission_number)


@students_router.get("", response_model=PaginatedResponse[StudentProfileRead])
def list_students(
    db: DbSession,
    actor: StaffReadActor,
    search: Annotated[str | None, Query(max_length=120)] = None,
    status: StudentStatus | None = None,
    is_archived: bool | None = False,
    batch_id: UUID | None = None,
    sort_by: Literal[
        "full_name", "admission_number", "joining_date", "status", "created_at"
    ] = "joining_date",
    sort_dir: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[StudentProfileRead]:
    return StudentService.list_students(
        db,
        actor,
        search=search,
        status=status,
        is_archived=is_archived,
        batch_id=batch_id,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@students_router.get("/{student_id}", response_model=StudentProfileDetail)
def get_student(
    student_id: UUID,
    db: DbSession,
    actor: StaffReadActor,
) -> StudentProfileDetail:
    return StudentService.get_student_detail(db, student_id, actor)


@students_router.post("", response_model=StudentProfileRead, status_code=201)
def create_student(
    body: StudentProfileCreate,
    db: DbSession,
    actor: AdmissionsActor,
) -> StudentProfileRead:
    return StudentService.create_student(db, body, actor)


@students_router.patch("/{student_id}", response_model=StudentProfileRead)
def update_student(
    student_id: UUID,
    body: StudentProfileUpdate,
    db: DbSession,
    actor: AdmissionsActor,
) -> StudentProfileRead:
    return StudentService.update_student(db, student_id, body, actor)


@students_router.post("/{student_id}/archive", response_model=StudentProfileRead)
def archive_student(
    student_id: UUID,
    db: DbSession,
    actor: AdminActor,
    body: ArchiveRequest | None = None,
) -> StudentProfileRead:
    return StudentService.archive_student(
        db, student_id, actor, reason=body.reason if body else None
    )


@students_router.post("/{student_id}/restore", response_model=StudentProfileRead)
def restore_student(
    student_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> StudentProfileRead:
    return StudentService.restore_student(db, student_id, actor)


@students_router.delete("/{student_id}", status_code=204)
def delete_student(
    student_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> None:
    StudentService.delete_student(db, student_id, actor)


# =====================================================================
# Teachers
# =====================================================================

teachers_router = APIRouter(prefix="/teachers", tags=["teachers"])


@teachers_router.get("/me", response_model=TeacherProfileDetail)
def get_my_teacher_profile(
    db: DbSession,
    actor: TeacherSelfActor,
) -> TeacherProfileDetail:
    return TeacherService.get_my_profile(db, actor)


@teachers_router.get("", response_model=PaginatedResponse[TeacherProfileRead])
def list_teachers(
    db: DbSession,
    _: AdminActor,
    search: Annotated[str | None, Query(max_length=120)] = None,
    employment_status: EmploymentStatus | None = None,
    is_archived: bool | None = False,
    sort_by: Literal[
        "full_name", "employee_code", "joining_date", "employment_status"
    ] = "full_name",
    sort_dir: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[TeacherProfileRead]:
    return TeacherService.list_teachers(
        db,
        search=search,
        employment_status=employment_status,
        is_archived=is_archived,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@teachers_router.get("/{teacher_id}", response_model=TeacherProfileDetail)
def get_teacher(
    teacher_id: UUID,
    db: DbSession,
    _: AdminActor,
) -> TeacherProfileDetail:
    return TeacherService.get_teacher_detail(db, teacher_id)


@teachers_router.post("", response_model=TeacherProfileRead, status_code=201)
def create_teacher(
    body: TeacherProfileCreate,
    db: DbSession,
    actor: AdminActor,
) -> TeacherProfileRead:
    return TeacherService.create_teacher(db, body, actor)


@teachers_router.patch("/{teacher_id}", response_model=TeacherProfileRead)
def update_teacher(
    teacher_id: UUID,
    body: TeacherProfileUpdate,
    db: DbSession,
    actor: AdminActor,
) -> TeacherProfileRead:
    return TeacherService.update_teacher(db, teacher_id, body, actor)


@teachers_router.post("/{teacher_id}/archive", response_model=TeacherProfileRead)
def archive_teacher(
    teacher_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> TeacherProfileRead:
    return TeacherService.archive_teacher(db, teacher_id, actor)


@teachers_router.post("/{teacher_id}/restore", response_model=TeacherProfileRead)
def restore_teacher(
    teacher_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> TeacherProfileRead:
    return TeacherService.restore_teacher(db, teacher_id, actor)


@teachers_router.delete("/{teacher_id}", status_code=204)
def delete_teacher(
    teacher_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> None:
    TeacherService.delete_teacher(db, teacher_id, actor)


# =====================================================================
# Staff
# =====================================================================

staff_router = APIRouter(prefix="/staff", tags=["staff"])


@staff_router.get("", response_model=PaginatedResponse[StaffProfileRead])
def list_staff(
    db: DbSession,
    _: AdminActor,
    search: Annotated[str | None, Query(max_length=120)] = None,
    department: Annotated[str | None, Query(max_length=120)] = None,
    employment_status: EmploymentStatus | None = None,
    is_archived: bool | None = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[StaffProfileRead]:
    return StaffService.list_staff(
        db,
        search=search,
        department=department,
        employment_status=employment_status,
        is_archived=is_archived,
        page=page,
        page_size=page_size,
    )


@staff_router.get("/{staff_id}", response_model=StaffProfileRead)
def get_staff(
    staff_id: UUID,
    db: DbSession,
    _: AdminActor,
) -> StaffProfileRead:
    return StaffService.get_staff(db, staff_id)


@staff_router.post("", response_model=StaffProfileRead, status_code=201)
def create_staff(
    body: StaffProfileCreate,
    db: DbSession,
    actor: AdminActor,
) -> StaffProfileRead:
    return StaffService.create_staff(db, body, actor)


@staff_router.patch("/{staff_id}", response_model=StaffProfileRead)
def update_staff(
    staff_id: UUID,
    body: StaffProfileUpdate,
    db: DbSession,
    actor: AdminActor,
) -> StaffProfileRead:
    return StaffService.update_staff(db, staff_id, body, actor)


@staff_router.post("/{staff_id}/archive", response_model=StaffProfileRead)
def archive_staff(
    staff_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> StaffProfileRead:
    return StaffService.archive_staff(db, staff_id, actor)


@staff_router.post("/{staff_id}/restore", response_model=StaffProfileRead)
def restore_staff(
    staff_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> StaffProfileRead:
    return StaffService.restore_staff(db, staff_id, actor)


@staff_router.delete("/{staff_id}", status_code=204)
def delete_staff(
    staff_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> None:
    StaffService.delete_staff(db, staff_id, actor)


# =====================================================================
# Batches
# =====================================================================

batches_router = APIRouter(prefix="/batches", tags=["batches"])


@batches_router.get("", response_model=PaginatedResponse[BatchRead])
def list_batches(
    db: DbSession,
    actor: StaffReadActor,
    search: Annotated[str | None, Query(max_length=120)] = None,
    course_id: UUID | None = None,
    teacher_id: UUID | None = None,
    status: BatchStatus | None = None,
    include_archived: bool = False,
    sort_by: Literal["code", "name", "start_date", "status", "capacity"] = "code",
    sort_dir: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[BatchRead]:
    return BatchService.list_batches(
        db,
        actor,
        search=search,
        course_id=course_id,
        teacher_id=teacher_id,
        status=status,
        include_archived=include_archived,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@batches_router.get("/{batch_id}", response_model=BatchRead)
def get_batch(
    batch_id: UUID,
    db: DbSession,
    actor: StaffReadActor,
) -> BatchRead:
    return BatchService.get_batch(db, batch_id, actor)


@batches_router.get("/{batch_id}/capacity", response_model=BatchCapacityInfo)
def get_batch_capacity(
    batch_id: UUID,
    db: DbSession,
    actor: StaffReadActor,
) -> BatchCapacityInfo:
    return EnrolmentService.check_batch_capacity(db, batch_id, actor)


@batches_router.post("", response_model=BatchRead, status_code=201)
def create_batch(
    body: BatchCreate,
    db: DbSession,
    actor: AdminActor,
) -> BatchRead:
    return BatchService.create_batch(db, body, actor)


@batches_router.patch("/{batch_id}", response_model=BatchRead)
def update_batch(
    batch_id: UUID,
    body: BatchUpdate,
    db: DbSession,
    actor: AdminActor,
) -> BatchRead:
    return BatchService.update_batch(db, batch_id, body, actor)


@batches_router.post("/{batch_id}/archive", response_model=BatchRead)
def archive_batch(
    batch_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> BatchRead:
    return BatchService.archive_batch(db, batch_id, actor)


@batches_router.post("/{batch_id}/restore", response_model=BatchRead)
def restore_batch(
    batch_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> BatchRead:
    return BatchService.restore_batch(db, batch_id, actor)


@batches_router.delete("/{batch_id}", status_code=204)
def delete_batch(
    batch_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> None:
    BatchService.delete_batch(db, batch_id, actor)


# =====================================================================
# Enrolments
# =====================================================================

enrolments_router = APIRouter(prefix="/enrolments", tags=["enrolments"])


@enrolments_router.get("", response_model=PaginatedResponse[BatchStudentRead])
def list_enrolments(
    db: DbSession,
    actor: EnrolmentReadActor,
    student_id: UUID | None = None,
    batch_id: UUID | None = None,
    status: EnrolmentStatus | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[BatchStudentRead]:
    return EnrolmentService.list_enrolments(
        db,
        actor,
        student_id=student_id,
        batch_id=batch_id,
        status=status,
        page=page,
        page_size=page_size,
    )


@enrolments_router.get("/{enrolment_id}", response_model=BatchStudentRead)
def get_enrolment(
    enrolment_id: UUID,
    db: DbSession,
    actor: EnrolmentReadActor,
) -> BatchStudentRead:
    return EnrolmentService.get_enrolment(db, enrolment_id, actor)


@enrolments_router.post("", response_model=BatchStudentRead, status_code=201)
def enrol_student(
    body: EnrolmentCreate,
    db: DbSession,
    actor: AdmissionsActor,
) -> BatchStudentRead:
    return EnrolmentService.enrol_student(db, body, actor)


@enrolments_router.patch("/{enrolment_id}", response_model=BatchStudentRead)
def update_enrolment(
    enrolment_id: UUID,
    body: EnrolmentUpdate,
    db: DbSession,
    actor: AdminActor,
) -> BatchStudentRead:
    return EnrolmentService.update_enrolment(db, enrolment_id, body, actor)


@enrolments_router.post("/{enrolment_id}/withdraw", response_model=BatchStudentRead)
def withdraw_enrolment(
    enrolment_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> BatchStudentRead:
    return EnrolmentService.withdraw_enrolment(db, enrolment_id, actor)
