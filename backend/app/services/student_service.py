"""Backwards-compatible re-exports for Phase 6 services."""

from app.services.academics_service import (
    BatchService,
    CourseService,
    EnrolmentService,
    StaffService,
    StudentService,
    TeacherService,
)

__all__ = [
    "BatchService",
    "CourseService",
    "EnrolmentService",
    "StaffService",
    "StudentService",
    "TeacherService",
]
