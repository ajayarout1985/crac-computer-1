"""Management dashboard, institute settings, and audit schemas."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    TypeAdapter,
    field_validator,
)

http_url_adapter = TypeAdapter(HttpUrl)

DashboardPeriod = Literal["this_month", "last_month", "last_90_days", "this_year"]


class DashboardMetric(BaseModel):
    key: str
    label: str
    value: int


class DashboardActivity(BaseModel):
    id: UUID
    kind: str
    summary: str
    occurred_at: datetime


class DashboardSummary(BaseModel):
    date_from: date
    date_to: date
    metrics: list[DashboardMetric]
    activity: list[DashboardActivity]


class DashboardKpiCard(BaseModel):
    key: str
    label: str
    value: int | str
    raw_amount: Decimal | None = None
    gross_value: str | None = None
    delta_percent: float | None = None
    tone: Literal["blue", "green", "purple", "orange"]
    sparkline: list[float] = Field(default_factory=list)


class CategoryBreakdownItem(BaseModel):
    category: str
    count: int
    percentage: float


class TrendPoint(BaseModel):
    label: str
    current_amount: Decimal
    previous_amount: Decimal


class TopCourseItem(BaseModel):
    course_id: UUID
    course_code: str
    course_title: str
    enrolled_count: int
    percentage: float


class DashboardAnalytics(BaseModel):
    period: DashboardPeriod
    date_from: date
    date_to: date
    previous_from: date
    previous_to: date
    institute_name: str
    institute_address: str
    currency: str = "INR"
    kpis: list[DashboardKpiCard]
    total_enrolled_students: int
    category_breakdown: list[CategoryBreakdownItem]
    collection_trend: list[TrendPoint] | None = None
    trend_max_amount: Decimal | None = None
    top_courses: list[TopCourseItem]
    recent_activities: list[DashboardActivity]
    can_view_finance: bool
    can_view_audit: bool


class InstituteSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    address: str
    phone: str | None
    email: EmailStr | None
    website: str | None
    updated_at: datetime | None = None


class InstituteSettingsUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    address: str = Field(min_length=2, max_length=320)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    website: str | None = Field(default=None, max_length=254)

    @field_validator("name", "address", "phone", "website", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("website")
    @classmethod
    def validate_website(cls, value: str | None) -> str | None:
        if value is not None:
            http_url_adapter.validate_python(value)
        return value


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID | None
    action: str
    entity_type: str
    entity_id: UUID | None
    summary: str
    occurred_at: datetime
