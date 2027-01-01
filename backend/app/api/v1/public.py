"""Public, read-only institute content and validated public submissions."""

import hashlib
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.dependencies import get_db
from app.core.public_rate_limit import enforce_public_rate_limit
from app.models.public import Certificate, Course, Enquiry, InstituteSetting
from app.schemas.public import (
    CertificateVerificationRequest,
    CertificateVerificationResult,
    CoursePublic,
    EnquiryCreate,
    EnquiryReceipt,
    InstitutePublic,
)

router = APIRouter(prefix="/public", tags=["public"])
DbSession = Annotated[Session, Depends(get_db)]


def _client_ip(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


def _published_course_query():
    return (
        select(Course)
        .options(selectinload(Course.modules))
        .where(Course.is_published.is_(True), Course.status == "active")
    )


@router.get("/institute", response_model=InstitutePublic)
def get_institute_information(db: DbSession) -> InstitutePublic:
    institute = db.get(InstituteSetting, 1)
    if institute is not None:
        return InstitutePublic(
            name=institute.name,
            address=institute.address,
            phone=institute.phone,
            email=institute.email,
            website=institute.website,
        )
    return InstitutePublic(
        name=settings.institute_name,
        address=settings.institute_address,
        phone=settings.institute_phone or None,
        email=settings.institute_email or None,
        website=settings.institute_website or None,
    )


@router.get("/courses", response_model=list[CoursePublic])
def list_published_courses(
    db: DbSession,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[Course]:
    return list(
        db.scalars(
            _published_course_query()
            .order_by(Course.title)
            .offset(offset)
            .limit(limit)
        )
    )


@router.get("/courses/{slug}", response_model=CoursePublic)
def get_published_course(slug: str, db: DbSession) -> Course:
    course = db.scalar(
        _published_course_query().where(Course.slug == slug)
    )
    if course is None:
        raise HTTPException(status_code=404, detail="Published course was not found.")
    return course


@router.post("/enquiries", response_model=EnquiryReceipt, status_code=201)
def submit_enquiry(
    body: EnquiryCreate,
    request: Request,
    db: DbSession,
) -> EnquiryReceipt:
    enforce_public_rate_limit(
        db,
        purpose="enquiry",
        client_ip=_client_ip(request),
        maximum_requests=5,
        window_seconds=60 * 60,
    )
    if body.interested_course_id is not None:
        course_is_public = db.scalar(
            select(Course.id).where(
                Course.id == body.interested_course_id,
                Course.is_published.is_(True),
                Course.status == "active",
            )
        )
        if course_is_public is None:
            raise HTTPException(
                status_code=422,
                detail="Select a currently published course.",
            )

    enquiry = Enquiry(
        full_name=body.full_name,
        phone=body.phone,
        email=str(body.email).lower() if body.email else None,
        interested_course_id=body.interested_course_id,
        preferred_contact_time=body.preferred_contact_time,
        message=body.message,
        privacy_consent_at=datetime.now(UTC),
    )
    db.add(enquiry)
    db.commit()
    db.refresh(enquiry)
    return EnquiryReceipt(reference_id=enquiry.id)


@router.post(
    "/certificate-verification",
    response_model=CertificateVerificationResult,
)
def verify_certificate(
    body: CertificateVerificationRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> CertificateVerificationResult:
    response.headers["Cache-Control"] = "no-store"
    enforce_public_rate_limit(
        db,
        purpose="certificate-verification",
        client_ip=_client_ip(request),
        maximum_requests=30,
        window_seconds=60,
    )
    token_hash = hashlib.sha256(
        body.verification_token.encode("utf-8")
    ).hexdigest()
    certificate = db.scalar(
        select(Certificate).where(
            Certificate.verification_token_hash == token_hash,
            Certificate.status == "issued",
        )
    )
    if certificate is None:
        return CertificateVerificationResult(valid=False)
    return CertificateVerificationResult(
        valid=True,
        certificate_number=certificate.certificate_number,
        student_name=certificate.student_name,
        course_name=certificate.course_name,
        issue_date=certificate.issue_date,
    )
