"""Pydantic v2 schemas for Phase 9 certificate templates, issuance, preview, and revocation."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

CertificateStatus = Literal["draft", "issued", "revoked"]


def _strip_optional(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


def _strip_required(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


# ---- Certificate Templates ----


class CertificateTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    title_text: str
    body_text: str
    signatory_name: str | None = None
    signatory_designation: str | None = None
    footer_text: str | None = None
    is_default: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CertificateTemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    title_text: str = Field(
        default="CERTIFICATE OF COMPLETION", min_length=2, max_length=160
    )
    body_text: str = Field(min_length=10, max_length=5000)
    signatory_name: str | None = Field(default=None, max_length=120)
    signatory_designation: str | None = Field(default=None, max_length=120)
    footer_text: str | None = Field(default=None, max_length=240)
    is_default: bool = False
    is_active: bool = True

    @field_validator("name", "title_text", "body_text", mode="before")
    @classmethod
    def strip_req(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator(
        "signatory_name", "signatory_designation", "footer_text", mode="before"
    )
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)


class CertificateTemplateUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    title_text: str | None = Field(default=None, min_length=2, max_length=160)
    body_text: str | None = Field(default=None, min_length=10, max_length=5000)
    signatory_name: str | None = Field(default=None, max_length=120)
    signatory_designation: str | None = Field(default=None, max_length=120)
    footer_text: str | None = Field(default=None, max_length=240)
    is_default: bool | None = None
    is_active: bool | None = None

    @field_validator(
        "name",
        "title_text",
        "body_text",
        "signatory_name",
        "signatory_designation",
        "footer_text",
        mode="before",
    )
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)


# ---- Certificate Create / Preview / Read ----


class CertificateCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: UUID
    course_id: UUID | None = None
    enrolment_id: UUID | None = None
    template_id: UUID | None = None
    student_name: str | None = Field(default=None, min_length=2, max_length=160)
    course_name: str | None = Field(default=None, min_length=2, max_length=160)
    completion_date: date | None = None
    issue_date: date | None = None
    grade: str | None = Field(default=None, max_length=32)
    issue_immediately: bool = False

    @field_validator("student_name", "course_name", "grade", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)


class CertificatePreview(BaseModel):
    certificate_number: str
    institute_name: str
    institute_address: str
    student_name: str
    course_name: str
    completion_date: date | None = None
    issue_date: date
    grade: str | None = None
    template_name: str | None = None
    title_text: str
    body_text: str
    signatory_name: str | None = None
    signatory_designation: str | None = None
    footer_text: str | None = None
    verification_url_preview: str


class CertificateRead(BaseModel):
    """Certificate metadata. NEVER exposes verification_token_hash or private storage path."""

    id: UUID
    certificate_number: str
    student_id: UUID | None = None
    course_id: UUID | None = None
    enrolment_id: UUID | None = None
    template_id: UUID | None = None
    student_name: str
    course_name: str
    issue_date: date
    completion_date: date | None = None
    grade: str | None = None
    status: CertificateStatus
    has_pdf: bool
    issued_at: datetime | None = None
    revoked_at: datetime | None = None
    revoke_reason: str | None = None
    reissued_from_id: UUID | None = None
    created_at: datetime
    updated_at: datetime | None = None


class CertificateIssuedResponse(CertificateRead):
    """Returned ONCE upon issue/reissue so admin can share QR verification URL/token."""

    verification_token: str
    verification_url: str


class CertificateListItem(BaseModel):
    id: UUID
    certificate_number: str
    student_id: UUID | None = None
    student_name: str
    course_name: str
    issue_date: date
    grade: str | None = None
    status: CertificateStatus
    has_pdf: bool
    issued_at: datetime | None = None
    revoked_at: datetime | None = None


class CertificateRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def strip_reason(cls, value: object) -> object:
        return _strip_required(value)


class CertificateReissueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)
    student_name: str | None = Field(default=None, min_length=2, max_length=160)
    course_name: str | None = Field(default=None, min_length=2, max_length=160)
    completion_date: date | None = None
    grade: str | None = Field(default=None, max_length=32)
    template_id: UUID | None = None

    @field_validator("reason", mode="before")
    @classmethod
    def strip_reason(cls, value: object) -> object:
        return _strip_required(value)

    @field_validator("student_name", "course_name", "grade", mode="before")
    @classmethod
    def strip_opt(cls, value: object) -> object:
        return _strip_optional(value)
