"""Phase 8 API routers: batch attendance and optional assessments/results."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import DbSession, require_roles
from app.models import Role, User
from app.schemas.attendance import (
    AssessmentCreate,
    AssessmentDetail,
    AssessmentRead,
    AssessmentResultsUpsert,
    AssessmentUpdate,
    AttendanceRecordsUpsert,
    AttendanceSessionCreate,
    AttendanceSessionDetail,
    AttendanceSessionSummary,
    StudentAssessmentResultEntry,
    StudentAttendanceSummary,
)
from app.schemas.student import PaginatedResponse
from app.services.attendance_service import AssessmentService, AttendanceService

StaffActor = Annotated[
    User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN, Role.TEACHER))
]
ViewActor = Annotated[
    User,
    Depends(
        require_roles(Role.SUPER_ADMIN, Role.ADMIN, Role.TEACHER, Role.STUDENT)
    ),
]

attendance_router = APIRouter(prefix="/attendance", tags=["attendance"])
assessments_router = APIRouter(prefix="/assessments", tags=["assessments"])


# ---- Attendance ----


@attendance_router.get("/my", response_model=StudentAttendanceSummary)
def get_my_attendance(
    db: DbSession,
    actor: ViewActor,
) -> StudentAttendanceSummary:
    return AttendanceService.get_my_attendance(db, actor)


@attendance_router.get(
    "/students/{student_id}", response_model=StudentAttendanceSummary
)
def get_student_attendance(
    student_id: UUID,
    db: DbSession,
    actor: ViewActor,
) -> StudentAttendanceSummary:
    return AttendanceService.get_student_attendance(db, student_id, actor)


@attendance_router.post("/sessions", response_model=AttendanceSessionDetail, status_code=201)
def create_attendance_session(
    body: AttendanceSessionCreate,
    db: DbSession,
    actor: StaffActor,
) -> AttendanceSessionDetail:
    return AttendanceService.create_session(db, body, actor)


@attendance_router.get(
    "/sessions", response_model=PaginatedResponse[AttendanceSessionSummary]
)
def list_attendance_sessions(
    db: DbSession,
    actor: StaffActor,
    batch_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[AttendanceSessionSummary]:
    return AttendanceService.list_sessions(
        db,
        actor,
        batch_id=batch_id,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@attendance_router.get(
    "/sessions/{session_id}", response_model=AttendanceSessionDetail
)
def get_attendance_session(
    session_id: UUID,
    db: DbSession,
    actor: StaffActor,
) -> AttendanceSessionDetail:
    return AttendanceService.get_session(db, session_id, actor)


@attendance_router.put(
    "/sessions/{session_id}/records", response_model=AttendanceSessionDetail
)
def upsert_attendance_records(
    session_id: UUID,
    body: AttendanceRecordsUpsert,
    db: DbSession,
    actor: StaffActor,
) -> AttendanceSessionDetail:
    return AttendanceService.upsert_records(db, session_id, body.records, actor)


# ---- Assessments & Results ----


@assessments_router.get("/my-results", response_model=list[StudentAssessmentResultEntry])
def get_my_assessment_results(
    db: DbSession,
    actor: ViewActor,
) -> list[StudentAssessmentResultEntry]:
    return AssessmentService.get_my_results(db, actor)


@assessments_router.get(
    "/students/{student_id}/results",
    response_model=list[StudentAssessmentResultEntry],
)
def get_student_assessment_results(
    student_id: UUID,
    db: DbSession,
    actor: ViewActor,
) -> list[StudentAssessmentResultEntry]:
    return AssessmentService.get_student_results(db, student_id, actor)


@assessments_router.post("", response_model=AssessmentDetail, status_code=201)
def create_assessment(
    body: AssessmentCreate,
    db: DbSession,
    actor: StaffActor,
) -> AssessmentDetail:
    return AssessmentService.create_assessment(db, body, actor)


@assessments_router.get("", response_model=PaginatedResponse[AssessmentRead])
def list_assessments(
    db: DbSession,
    actor: StaffActor,
    batch_id: UUID | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[AssessmentRead]:
    return AssessmentService.list_assessments(
        db, actor, batch_id=batch_id, page=page, page_size=page_size
    )


@assessments_router.get("/{assessment_id}", response_model=AssessmentDetail)
def get_assessment(
    assessment_id: UUID,
    db: DbSession,
    actor: StaffActor,
) -> AssessmentDetail:
    return AssessmentService.get_assessment(db, assessment_id, actor)


@assessments_router.patch("/{assessment_id}", response_model=AssessmentDetail)
def update_assessment(
    assessment_id: UUID,
    body: AssessmentUpdate,
    db: DbSession,
    actor: StaffActor,
) -> AssessmentDetail:
    return AssessmentService.update_assessment(db, assessment_id, body, actor)


@assessments_router.put("/{assessment_id}/results", response_model=AssessmentDetail)
def upsert_assessment_results(
    assessment_id: UUID,
    body: AssessmentResultsUpsert,
    db: DbSession,
    actor: StaffActor,
) -> AssessmentDetail:
    return AssessmentService.upsert_results(db, assessment_id, body.results, actor)
