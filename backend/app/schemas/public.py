"""Validated public website API schemas."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class InstitutePublic(BaseModel):
    name: str
    address: str
    phone: str | None
    email: str | None
    website: str | None = None


class CourseModulePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    description: str | None
    sort_order: int


class CoursePublic(BaseModel):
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
    mode: str
    fee_amount: Decimal | None
    currency: str
    internship_available: bool
    modules: list[CourseModulePublic]


class EnquiryCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(
        min_length=7,
        max_length=32,
        pattern=r"^[0-9+().\-\s]+$",
    )
    email: EmailStr | None = None
    interested_course_id: UUID | None = None
    preferred_contact_time: str | None = Field(default=None, max_length=100)
    message: str = Field(min_length=10, max_length=2000)
    privacy_consent: bool

    @field_validator("full_name", "phone", "message", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower() or None
        return value

    @field_validator("preferred_contact_time", mode="before")
    @classmethod
    def normalize_contact_time(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("phone")
    @classmethod
    def require_phone_digits(cls, value: str) -> str:
        digits = sum(character.isdigit() for character in value)
        if not 7 <= digits <= 15:
            raise ValueError("Phone must contain between 7 and 15 digits.")
        return value

    @field_validator("privacy_consent")
    @classmethod
    def require_consent(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Consent is required to submit an enquiry.")
        return value


class EnquiryReceipt(BaseModel):
    reference_id: UUID


class CertificateVerificationRequest(BaseModel):
    verification_token: str = Field(min_length=32, max_length=128)

    @field_validator("verification_token", mode="before")
    @classmethod
    def strip_verification_token(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class CertificateVerificationResult(BaseModel):
    valid: bool
    certificate_number: str | None = None
    student_name: str | None = None
    course_name: str | None = None
    issue_date: date | None = None
