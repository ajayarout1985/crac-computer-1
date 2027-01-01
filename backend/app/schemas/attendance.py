"""Pydantic v2 schemas for Phase 8 attendance sessions/records and assessments/results."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AttendanceStatus = Literal["present", "absent", "late", "excused"]
AssessmentType = Literal["quiz", "assignment", "practical", "exam", "project", "other"]
ResultStatus = Literal["graded", "absent", "excused"]


def _strip_opt(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


# ---- Attendance ----


class AttendanceRecordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: UUID
    status: AttendanceStatus
    remarks: str | None = Field(default=None, max_length=240)

    @field_validator("remarks", mode="before")
    @classmethod
    def clean_remarks(cls, value: object) -> object:
        return _strip_opt(value)


class AttendanceSessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: UUID
    session_date: date
    topic: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    records: list[AttendanceRecordInput] = Field(default_factory=list)

    @field_validator("topic", "notes", mode="before")
    @classmethod
    def clean_text(cls, value: object) -> object:
        return _strip_opt(value)

    @model_validator(mode="after")
    def no_duplicate_students(self) -> "AttendanceSessionCreate":
        seen: set[UUID] = set()
        for rec in self.records:
            if rec.student_id in seen:
                raise ValueError("Duplicate student_id in attendance records.")
            seen.add(rec.student_id)
        return self


class AttendanceRecordsUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    records: list[AttendanceRecordInput] = Field(min_length=1)

    @model_validator(mode="after")
    def no_duplicate_students(self) -> "AttendanceRecordsUpsert":
        seen: set[UUID] = set()
        for rec in self.records:
            if rec.student_id in seen:
                raise ValueError("Duplicate student_id in attendance records.")
            seen.add(rec.student_id)
        return self


class AttendanceRecordRead(BaseModel):
    id: UUID
    session_id: UUID
    student_id: UUID
    admission_number: str
    student_name: str
    status: AttendanceStatus
    remarks: str | None = None


class AttendanceSessionSummary(BaseModel):
    id: UUID
    batch_id: UUID
    batch_code: str
    batch_name: str
    course_title: str
    session_date: date
    topic: str | None = None
    notes: str | None = None
    total_records: int
    present_count: int
    absent_count: int
    late_count: int
    excused_count: int
    created_at: datetime


class AttendanceSessionDetail(AttendanceSessionSummary):
    records: list[AttendanceRecordRead] = Field(default_factory=list)


class StudentAttendanceEntry(BaseModel):
    session_id: UUID
    batch_code: str
    batch_name: str
    course_title: str
    session_date: date
    topic: str | None = None
    status: AttendanceStatus
    remarks: str | None = None


class StudentAttendanceSummary(BaseModel):
    student_id: UUID
    admission_number: str
    full_name: str
    total_sessions: int
    present_count: int
    absent_count: int
    late_count: int
    excused_count: int
    attendance_percentage: Decimal
    entries: list[StudentAttendanceEntry] = Field(default_factory=list)


# ---- Assessments & Results ----


class AssessmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: UUID
    title: str = Field(min_length=2, max_length=160)
    assessment_type: AssessmentType = "exam"
    max_marks: Decimal = Field(gt=0, le=1000)
    pass_marks: Decimal = Field(default=Decimal("0.00"), ge=0, le=1000)
    assessment_date: date
    description: str | None = Field(default=None, max_length=2000)
    is_released: bool = False

    @field_validator("title", mode="before")
    @classmethod
    def clean_title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def clean_desc(cls, value: object) -> object:
        return _strip_opt(value)

    @model_validator(mode="after")
    def validate_marks(self) -> "AssessmentCreate":
        if self.pass_marks > self.max_marks:
            raise ValueError("pass_marks cannot exceed max_marks.")
        return self


class AssessmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=160)
    assessment_type: AssessmentType | None = None
    max_marks: Decimal | None = Field(default=None, gt=0, le=1000)
    pass_marks: Decimal | None = Field(default=None, ge=0, le=1000)
    assessment_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)
    is_released: bool | None = None


class AssessmentResultInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: UUID
    status: ResultStatus = "graded"
    marks_obtained: Decimal | None = Field(default=None, ge=0, le=1000)
    grade: str | None = Field(default=None, max_length=16)
    remarks: str | None = Field(default=None, max_length=240)

    @field_validator("grade", "remarks", mode="before")
    @classmethod
    def clean_opt(cls, value: object) -> object:
        return _strip_opt(value)

    @model_validator(mode="after")
    def check_status_marks(self) -> "AssessmentResultInput":
        if self.status == "graded" and self.marks_obtained is None:
            raise ValueError("marks_obtained is required when status is 'graded'.")
        return self


class AssessmentResultsUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[AssessmentResultInput] = Field(min_length=1)

    @model_validator(mode="after")
    def no_duplicates(self) -> "AssessmentResultsUpsert":
        seen: set[UUID] = set()
        for res in self.results:
            if res.student_id in seen:
                raise ValueError("Duplicate student_id in assessment results.")
            seen.add(res.student_id)
        return self


class AssessmentResultRead(BaseModel):
    id: UUID
    assessment_id: UUID
    student_id: UUID
    admission_number: str
    student_name: str
    status: ResultStatus
    marks_obtained: Decimal | None = None
    grade: str | None = None
    remarks: str | None = None
    passed: bool | None = None


class AssessmentRead(BaseModel):
    id: UUID
    batch_id: UUID
    batch_code: str
    batch_name: str
    course_title: str
    title: str
    assessment_type: AssessmentType
    max_marks: Decimal
    pass_marks: Decimal
    assessment_date: date
    description: str | None = None
    is_released: bool
    result_count: int = 0


class AssessmentDetail(AssessmentRead):
    results: list[AssessmentResultRead] = Field(default_factory=list)


class StudentAssessmentResultEntry(BaseModel):
    assessment_id: UUID
    batch_code: str
    course_title: str
    title: str
    assessment_type: AssessmentType
    assessment_date: date
    max_marks: Decimal
    pass_marks: Decimal
    status: ResultStatus
    marks_obtained: Decimal | None = None
    grade: str | None = None
    passed: bool | None = None
    remarks: str | None = None
