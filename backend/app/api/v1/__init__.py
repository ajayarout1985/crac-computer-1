"""CRAC COMPUTER — API v1 routes."""

from fastapi import APIRouter

from app.api.v1.academics import (
    batches_router,
    courses_router,
    enrolments_router,
    staff_router,
    students_router,
    teachers_router,
)
from app.api.v1.attendance import assessments_router, attendance_router
from app.api.v1.auth import router as auth_router
from app.api.v1.certificates import router as certificates_router
from app.api.v1.finance import (
    fees_router,
    payments_router,
    receipts_router,
    reports_router as finance_reports_router,
)
from app.api.v1.management import router as management_router
from app.api.v1.public import router as public_router
from app.api.v1.reports import router as reports_router
from app.api.v1.system import router as system_router

router = APIRouter(prefix="/v1", tags=["v1"])
router.include_router(auth_router)
router.include_router(management_router)
router.include_router(courses_router)
router.include_router(batches_router)
router.include_router(students_router)
router.include_router(enrolments_router)
router.include_router(teachers_router)
router.include_router(staff_router)
router.include_router(fees_router)
router.include_router(payments_router)
router.include_router(receipts_router)
router.include_router(finance_reports_router)
router.include_router(reports_router)
router.include_router(attendance_router)
router.include_router(assessments_router)
router.include_router(certificates_router)
router.include_router(public_router)
router.include_router(system_router)
