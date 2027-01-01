"""Pydantic v2 schemas for courses, batches, teachers, staff, students, and enrolments."""

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.auth import UserRead

T = TypeVar("T")

StudentStatus = Literal["active", "completed", "discontinued", "suspended"]
EmploymentStatus = Literal["active", "inactive", "resigned"]
CourseMode = Literal["classroom", "online", "hybrid"]
CourseStatus = Literal["active", "archived"]
BatchStatus = Literal[
    "planned", "active", "completed", "discontinued", "suspended", "archived"
]
EnrolmentStatus = Literal["active", "completed", "withdrawn", "suspended"]


def _strip_optional(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


def _strip_required(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _normalize_code(value: object) -> object:
    if isinstance(value, str):
        return value.strip().upper() or None
    return value


def _normalize_email(value: object) -> object:
    if isinstance(value, str):
        return value.strip().lower() or None
    return value


def _validate_phone_digits(value: str | None) -> str | None:
    if value is None:
        return None
    digits = sum(ch.isdigit() for ch in value)
    if not 7 <= digits <= 15:
        raise ValueError("Phone number must contain between 7 and 15 digits.")
    return value


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class ArchiveRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=240)

    @field_validator("reason", mode="before")
    @classmethod
    def strip_reason(cls, value: object) -> object:
        return _strip_optional(value)


# ---- Summaries (safe minimal projections; no personal staff contact details) ----


class CourseSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    slug: str
    title: str
    category: str
    mode: CourseMode
    fee_amount: Decimal | None = None
    currency: str
    status: CourseStatus
    is_published: bool


class TeacherSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    designation: str | None = None


class StudentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    admission_number: str
    full_name: str
    phone: str
    status: StudentStatus
    is_archived: bool


class BatchSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    course_id: UUID
    start_date: date
    end_date: date
    schedule: str
    capacity: int
    classroom: str | None = None
    status: BatchStatus
    course: CourseSummary | None = None
    teacher: TeacherSummary | None = None


# ---- Course & Module Management ----


class CourseModuleInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    sort_order: int = Field(default=0, ge=0)

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator("description", mode="before")
    @classmethod
    def strip_desc(cls, value: object) -> object:
        return _strip_optional(value)


class CourseModuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_id: UUID
    title: str
    description: str | None = None
    sort_order: int


class CourseManageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    slug: str
    title: str
    category: str
    short_description: str
    description: str
    duration: str
    eligibility: str
    learning_outcomes: list[str]
    mode: CourseMode
    fee_amount: Decimal | None = None
    currency: str
    internship_available: bool
    is_published: bool
    status: CourseStatus
    modules: list[CourseModuleRead] = Field(default_factory=list)
    batch_count: int = 0
    active_enrolment_count: int = 0
    created_at: datetime
    updated_at: datetime


class CourseCreate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    slug: str | None = Field(default=None, max_length=120)
    title: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    short_description: str = Field(min_length=5, max_length=320)
    description: str = Field(min_length=10, max_length=10000)
    duration: str = Field(min_length=2, max_length=100)
    eligibility: str = Field(min_length=2, max_length=320)
    learning_outcomes: list[str] = Field(default_factory=list)
    mode: CourseMode = "classroom"
    fee_amount: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    internship_available: bool = False
    is_published: bool = False
    modules: list[CourseModuleInput] = Field(default_factory=list)

    @field_validator("code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator("slug", mode="before")
    @classmethod
    def norm_slug(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower() or None
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def norm_currency(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator(
        "title", "category", "short_description", "description", "duration", "eligibility",
        mode="before",
    )
    @classmethod
    def strip_fields(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator("learning_outcomes")
    @classmethod
    def clean_outcomes(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if item and item.strip()]


class CourseUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    slug: str | None = Field(default=None, min_length=2, max_length=120)
    title: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    short_description: str | None = Field(default=None, min_length=5, max_length=320)
    description: str | None = Field(default=None, min_length=10, max_length=10000)
    duration: str | None = Field(default=None, min_length=2, max_length=100)
    eligibility: str | None = Field(default=None, min_length=2, max_length=320)
    learning_outcomes: list[str] | None = None
    mode: CourseMode | None = None
    fee_amount: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    internship_available: bool | None = None
    is_published: bool | None = None
    modules: list[CourseModuleInput] | None = None

    @field_validator("code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator("slug", mode="before")
    @classmethod
    def norm_slug(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower() or None
        return value

    @field_validator("currency", mode="before")
    @classmethod
    def norm_currency(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("learning_outcomes")
    @classmethod
    def clean_outcomes(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return [item.strip() for item in value if item and item.strip()]


# ---- Student Profiles ----


class DuplicateCheckResult(BaseModel):
    has_duplicates: bool
    matches: list[StudentSummary] = Field(default_factory=list)


class StudentProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None = None
    admission_number: str
    full_name: str
    guardian_name: str | None = None
    date_of_birth: date | None = None
    phone: str
    alternate_phone: str | None = None
    email: str | None = None
    address: str | None = None
    photo: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    joining_date: date
    status: StudentStatus
    notes: str | None = None
    is_archived: bool = False
    archived_at: datetime | None = None
    archived_reason: str | None = None
    active_enrolment_count: int = 0
    created_at: datetime
    updated_at: datetime
    user: UserRead | None = None


class StudentProfileCreate(BaseModel):
    admission_number: str | None = Field(default=None, min_length=3, max_length=32)
    full_name: str = Field(min_length=2, max_length=160)
    guardian_name: str | None = Field(default=None, max_length=160)
    date_of_birth: date | None = None
    phone: str = Field(min_length=7, max_length=32, pattern=r"^[0-9+().\-\s]+$")
    alternate_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=2000)
    photo: str | None = Field(default=None, max_length=512)
    emergency_contact_name: str | None = Field(default=None, max_length=160)
    emergency_contact_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    joining_date: date
    status: StudentStatus = "active"
    notes: str | None = Field(default=None, max_length=4000)
    user_id: UUID | None = None
    allow_duplicate: bool = False
    override_reason: str | None = Field(default=None, max_length=240)

    @field_validator("admission_number", mode="before")
    @classmethod
    def norm_adm(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("full_name", "phone", mode="before")
    @classmethod
    def strip_req(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator(
        "guardian_name",
        "alternate_phone",
        "address",
        "photo",
        "emergency_contact_name",
        "emergency_contact_phone",
        "notes",
        "override_reason",
        mode="before",
    )
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("phone", "alternate_phone", "emergency_contact_phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return _validate_phone_digits(value)


class StudentProfileUpdate(BaseModel):
    admission_number: str | None = Field(default=None, min_length=3, max_length=32)
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    guardian_name: str | None = Field(default=None, max_length=160)
    date_of_birth: date | None = None
    phone: str | None = Field(
        default=None, min_length=7, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    alternate_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=2000)
    photo: str | None = Field(default=None, max_length=512)
    emergency_contact_name: str | None = Field(default=None, max_length=160)
    emergency_contact_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    joining_date: date | None = None
    status: StudentStatus | None = None
    notes: str | None = Field(default=None, max_length=4000)
    user_id: UUID | None = None

    @field_validator("admission_number", mode="before")
    @classmethod
    def norm_adm(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator(
        "guardian_name",
        "alternate_phone",
        "address",
        "photo",
        "emergency_contact_name",
        "emergency_contact_phone",
        "notes",
        mode="before",
    )
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("phone", "alternate_phone", "emergency_contact_phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return _validate_phone_digits(value)


class StudentSelfContactUpdate(BaseModel):
    """Only explicitly permitted contact fields a student may self-update."""

    phone: str | None = Field(
        default=None, min_length=7, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    alternate_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=2000)
    emergency_contact_name: str | None = Field(default=None, max_length=160)
    emergency_contact_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )

    @field_validator(
        "alternate_phone",
        "address",
        "emergency_contact_name",
        "emergency_contact_phone",
        mode="before",
    )
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("phone", "alternate_phone", "emergency_contact_phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return _validate_phone_digits(value)


# ---- Teacher Profiles ----


class TeacherProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None = None
    employee_code: str | None = None
    full_name: str
    phone: str
    alternate_phone: str | None = None
    email: str | None = None
    designation: str | None = None
    specialization: str | None = None
    joining_date: date
    employment_status: EmploymentStatus
    address: str | None = None
    notes: str | None = None
    is_archived: bool = False
    archived_at: datetime | None = None
    assigned_batch_count: int = 0
    created_at: datetime
    updated_at: datetime
    user: UserRead | None = None


class TeacherProfileCreate(BaseModel):
    employee_code: str | None = Field(default=None, min_length=2, max_length=32)
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=7, max_length=32, pattern=r"^[0-9+().\-\s]+$")
    alternate_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    email: EmailStr | None = None
    designation: str | None = Field(default=None, max_length=120)
    specialization: str | None = Field(default=None, max_length=200)
    joining_date: date
    employment_status: EmploymentStatus = "active"
    address: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    user_id: UUID | None = None

    @field_validator("employee_code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator("full_name", "phone", mode="before")
    @classmethod
    def strip_req(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator(
        "alternate_phone", "designation", "specialization", "address", "notes",
        mode="before",
    )
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("phone", "alternate_phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return _validate_phone_digits(value)


class TeacherProfileUpdate(BaseModel):
    employee_code: str | None = Field(default=None, min_length=2, max_length=32)
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(
        default=None, min_length=7, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    alternate_phone: str | None = Field(
        default=None, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    email: EmailStr | None = None
    designation: str | None = Field(default=None, max_length=120)
    specialization: str | None = Field(default=None, max_length=200)
    joining_date: date | None = None
    employment_status: EmploymentStatus | None = None
    address: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    user_id: UUID | None = None

    @field_validator("employee_code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator(
        "alternate_phone", "designation", "specialization", "address", "notes",
        mode="before",
    )
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("phone", "alternate_phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return _validate_phone_digits(value)


# ---- Staff Profiles ----


class StaffProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None = None
    employee_code: str | None = None
    full_name: str
    phone: str
    email: str | None = None
    designation: str | None = None
    department: str | None = None
    joining_date: date
    employment_status: EmploymentStatus
    address: str | None = None
    notes: str | None = None
    is_archived: bool = False
    archived_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    user: UserRead | None = None


class StaffProfileCreate(BaseModel):
    employee_code: str | None = Field(default=None, min_length=2, max_length=32)
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=7, max_length=32, pattern=r"^[0-9+().\-\s]+$")
    email: EmailStr | None = None
    designation: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    joining_date: date
    employment_status: EmploymentStatus = "active"
    address: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    user_id: UUID | None = None

    @field_validator("employee_code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator("full_name", "phone", mode="before")
    @classmethod
    def strip_req(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator("designation", "department", "address", "notes", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return _validate_phone_digits(value)


class StaffProfileUpdate(BaseModel):
    employee_code: str | None = Field(default=None, min_length=2, max_length=32)
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(
        default=None, min_length=7, max_length=32, pattern=r"^[0-9+().\-\s]+$"
    )
    email: EmailStr | None = None
    designation: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    joining_date: date | None = None
    employment_status: EmploymentStatus | None = None
    address: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    user_id: UUID | None = None

    @field_validator("employee_code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator("designation", "department", "address", "notes", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, value: object) -> object:
        return _normalize_email(value)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str | None) -> str | None:
        return _validate_phone_digits(value)


# ---- Batches ----


class BatchCapacityInfo(BaseModel):
    batch_id: UUID
    batch_code: str
    capacity: int
    current_enrolled: int
    available_slots: int
    at_capacity: bool


class BatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    course_id: UUID
    teacher_id: UUID | None = None
    start_date: date
    end_date: date
    schedule: str
    capacity: int
    classroom: str | None = None
    status: BatchStatus
    enrolled_count: int = 0
    available_slots: int = 0
    created_at: datetime
    updated_at: datetime
    course: CourseSummary | None = None
    teacher: TeacherSummary | None = None


class BatchCreate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    course_id: UUID
    teacher_id: UUID | None = None
    start_date: date
    end_date: date
    schedule: str = Field(min_length=2, max_length=200)
    capacity: int = Field(default=30, ge=1, le=500)
    classroom: str | None = Field(default=None, max_length=160)
    status: BatchStatus = "active"

    @field_validator("code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator("name", "schedule", mode="before")
    @classmethod
    def strip_req(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator("classroom", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @model_validator(mode="after")
    def validate_dates(self) -> "BatchCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        return self


class BatchUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32)
    name: str | None = Field(default=None, min_length=2, max_length=160)
    teacher_id: UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    schedule: str | None = Field(default=None, min_length=2, max_length=200)
    capacity: int | None = Field(default=None, ge=1, le=500)
    classroom: str | None = Field(default=None, max_length=160)
    status: BatchStatus | None = None

    @field_validator("code", mode="before")
    @classmethod
    def norm_code(cls, value: object) -> object:
        return _normalize_code(value)

    @field_validator("classroom", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)


# ---- Enrolments ----


class BatchStudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    student_id: UUID
    enrolment_date: date
    status: EnrolmentStatus
    agreed_fee: Decimal
    discount_amount: Decimal
    net_fee: Decimal = Decimal("0.00")
    capacity_override: bool = False
    capacity_override_reason: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
    batch: BatchSummary | None = None
    student: StudentSummary | None = None


class EnrolmentCreate(BaseModel):
    student_id: UUID
    batch_id: UUID
    enrolment_date: date | None = None
    status: EnrolmentStatus = "active"
    agreed_fee: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    capacity_override: bool = False
    capacity_override_reason: str | None = Field(default=None, max_length=240)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("capacity_override_reason", "notes", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)

    @model_validator(mode="after")
    def validate_discount(self) -> "EnrolmentCreate":
        if self.discount_amount > self.agreed_fee:
            raise ValueError("discount_amount cannot exceed agreed_fee.")
        return self


class EnrolmentUpdate(BaseModel):
    agreed_fee: Decimal | None = Field(default=None, ge=0)
    discount_amount: Decimal | None = Field(default=None, ge=0)
    status: EnrolmentStatus | None = None
    capacity_override: bool = False
    capacity_override_reason: str | None = Field(default=None, max_length=240)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("capacity_override_reason", "notes", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)


# ---- Profile Tabs Aggregate (Phase 6) ----


class StudentProfileDetail(StudentProfileRead):
    enrolments: list[BatchStudentRead] = Field(default_factory=list)


class TeacherProfileDetail(TeacherProfileRead):
    batches: list[BatchRead] = Field(default_factory=list)
