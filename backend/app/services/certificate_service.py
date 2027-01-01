"""Domain service for Phase 9 certificates, templates, PDF generation, and audit trail."""

from datetime import UTC, date, datetime
import hashlib
import math
from pathlib import Path
import secrets
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models import (
    AuditLog,
    Batch,
    BatchStudent,
    Certificate,
    CertificateTemplate,
    Course,
    InstituteSetting,
    Role,
    StudentProfile,
    User,
)
from app.schemas.certificates import (
    CertificateCreateRequest,
    CertificateIssuedResponse,
    CertificateListItem,
    CertificatePreview,
    CertificateRead,
    CertificateReissueRequest,
    CertificateTemplateCreate,
    CertificateTemplateRead,
    CertificateTemplateUpdate,
)
from app.schemas.student import PaginatedResponse
from app.services.certificate_renderer import (
    CertificateDocumentData,
    format_template_body,
    render_certificate_pdf,
    resolve_certificate_pdf_path,
)
from app.services.code_generator import next_code

DEFAULT_TITLE = "CERTIFICATE OF COMPLETION"
DEFAULT_BODY = (
    "This is to certify that {student_name} has successfully completed "
    "the course {course_name} conducted by CRAC COMPUTER."
)


def _audit(
    db: Session,
    actor: User,
    action: str,
    entity_type: str,
    entity_id: UUID | None,
    summary: str,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            summary=summary[:240],
        )
    )


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _verification_url(token: str) -> str:
    return f"{settings.frontend_base_url.rstrip('/')}/verify-certificate?token={token}"


def _next_certificate_number(db: Session, year: int) -> str:
    return next_code(db, "CERT", year, Certificate.certificate_number)


def _total_pages(total: int, page_size: int) -> int:
    return max(1, math.ceil(total / page_size)) if total > 0 else 1


def _to_read(cert: Certificate) -> CertificateRead:
    return CertificateRead(
        id=cert.id,
        certificate_number=cert.certificate_number,
        student_id=cert.student_id,
        course_id=cert.course_id,
        enrolment_id=cert.enrolment_id,
        template_id=cert.template_id,
        student_name=cert.student_name,
        course_name=cert.course_name,
        issue_date=cert.issue_date,
        completion_date=cert.completion_date,
        grade=cert.grade,
        status=cert.status,  # type: ignore[arg-type]
        has_pdf=bool(cert.pdf_storage_path),
        issued_at=cert.issued_at,
        revoked_at=cert.revoked_at,
        revoke_reason=cert.revoke_reason,
        reissued_from_id=cert.reissued_from_id,
        created_at=cert.created_at,
        updated_at=cert.updated_at,
    )


def _to_list_item(cert: Certificate) -> CertificateListItem:
    return CertificateListItem(
        id=cert.id,
        certificate_number=cert.certificate_number,
        student_id=cert.student_id,
        student_name=cert.student_name,
        course_name=cert.course_name,
        issue_date=cert.issue_date,
        grade=cert.grade,
        status=cert.status,  # type: ignore[arg-type]
        has_pdf=bool(cert.pdf_storage_path),
        issued_at=cert.issued_at,
        revoked_at=cert.revoked_at,
    )


def _resolve_template(
    db: Session, template_id: UUID | None
) -> tuple[CertificateTemplate | None, str, str, str | None, str | None, str | None]:
    template: CertificateTemplate | None = None
    if template_id is not None:
        template = db.get(CertificateTemplate, template_id)
        if template is None:
            raise HTTPException(
                status_code=404, detail="Certificate template not found."
            )
    else:
        template = db.scalar(
            select(CertificateTemplate)
            .where(
                CertificateTemplate.is_default.is_(True),
                CertificateTemplate.is_active.is_(True),
            )
            .limit(1)
        )
    if template is not None:
        return (
            template,
            template.title_text,
            template.body_text,
            template.signatory_name,
            template.signatory_designation,
            template.footer_text,
        )
    return None, DEFAULT_TITLE, DEFAULT_BODY, None, None, None


def _resolve_student_and_course(
    db: Session, body: CertificateCreateRequest
) -> tuple[StudentProfile, Course | None, str, str]:
    student = db.get(StudentProfile, body.student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    course: Course | None = None
    if body.enrolment_id is not None:
        enrolment = db.scalar(
            select(BatchStudent)
            .options(selectinload(BatchStudent.batch).selectinload(Batch.course))
            .where(BatchStudent.id == body.enrolment_id)
        )
        if enrolment is None:
            raise HTTPException(status_code=404, detail="Enrolment not found.")
        if enrolment.student_id != student.id:
            raise HTTPException(
                status_code=422,
                detail="Selected enrolment does not belong to this student.",
            )
        course = enrolment.batch.course
    elif body.course_id is not None:
        course = db.get(Course, body.course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Course not found.")

    student_name = body.student_name or student.full_name
    course_name = body.course_name or (course.title if course else "")
    if not course_name:
        raise HTTPException(
            status_code=422,
            detail="Provide course_id, enrolment_id, or course_name.",
        )
    return student, course, student_name, course_name


def _generate_pdf_for_cert(
    db: Session,
    cert: Certificate,
    token: str,
    now: datetime,
) -> str:
    institute = db.get(InstituteSetting, 1)
    _, title_text, body_tpl, sig_name, sig_desig, footer = _resolve_template(
        db, cert.template_id
    )
    rendered_body = format_template_body(
        body_tpl,
        student_name=cert.student_name,
        course_name=cert.course_name,
        completion_date=cert.completion_date,
        issue_date=cert.issue_date,
        grade=cert.grade,
        certificate_number=cert.certificate_number,
    )
    return render_certificate_pdf(
        CertificateDocumentData(
            institute_name=institute.name if institute else settings.institute_name,
            institute_address=(
                institute.address if institute else settings.institute_address
            ),
            institute_phone=institute.phone if institute else settings.institute_phone,
            institute_email=institute.email if institute else settings.institute_email,
            title_text=title_text,
            body_text=rendered_body,
            certificate_number=cert.certificate_number,
            student_name=cert.student_name,
            course_name=cert.course_name,
            completion_date=cert.completion_date,
            issue_date=cert.issue_date,
            issued_at=now,
            grade=cert.grade,
            signatory_name=sig_name,
            signatory_designation=sig_desig,
            footer_text=footer,
            verification_url=_verification_url(token),
        )
    )


class CertificateService:
    # ---- Templates ----

    @staticmethod
    def list_templates(db: Session) -> list[CertificateTemplateRead]:
        rows = db.scalars(
            select(CertificateTemplate).order_by(CertificateTemplate.name)
        ).all()
        return [CertificateTemplateRead.model_validate(t) for t in rows]

    @staticmethod
    def get_template(db: Session, template_id: UUID) -> CertificateTemplateRead:
        tmpl = db.get(CertificateTemplate, template_id)
        if tmpl is None:
            raise HTTPException(
                status_code=404, detail="Certificate template not found."
            )
        return CertificateTemplateRead.model_validate(tmpl)

    @staticmethod
    def create_template(
        db: Session, body: CertificateTemplateCreate, actor: User
    ) -> CertificateTemplateRead:
        if db.scalar(
            select(CertificateTemplate.id).where(CertificateTemplate.name == body.name)
        ):
            raise HTTPException(
                status_code=409,
                detail="A certificate template with this name already exists.",
            )
        if body.is_default:
            for existing in db.scalars(
                select(CertificateTemplate).where(
                    CertificateTemplate.is_default.is_(True)
                )
            ):
                existing.is_default = False
        tmpl = CertificateTemplate(**body.model_dump())
        db.add(tmpl)
        try:
            db.flush()
            _audit(
                db,
                actor,
                "certificate.template_created",
                "certificate_template",
                tmpl.id,
                f"Certificate template created: {tmpl.name}",
            )
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Certificate template name already exists.",
            ) from exc
        db.refresh(tmpl)
        return CertificateTemplateRead.model_validate(tmpl)

    @staticmethod
    def update_template(
        db: Session,
        template_id: UUID,
        body: CertificateTemplateUpdate,
        actor: User,
    ) -> CertificateTemplateRead:
        tmpl = db.get(CertificateTemplate, template_id)
        if tmpl is None:
            raise HTTPException(
                status_code=404, detail="Certificate template not found."
            )
        data = body.model_dump(exclude_unset=True)
        if "name" in data and data["name"] != tmpl.name:
            if db.scalar(
                select(CertificateTemplate.id).where(
                    CertificateTemplate.name == data["name"]
                )
            ):
                raise HTTPException(
                    status_code=409,
                    detail="A certificate template with this name already exists.",
                )
        if data.get("is_default") is True:
            for existing in db.scalars(
                select(CertificateTemplate).where(
                    CertificateTemplate.is_default.is_(True),
                    CertificateTemplate.id != template_id,
                )
            ):
                existing.is_default = False
        for field, value in data.items():
            setattr(tmpl, field, value)
        _audit(
            db,
            actor,
            "certificate.template_updated",
            "certificate_template",
            tmpl.id,
            f"Certificate template updated: {tmpl.name}",
        )
        db.commit()
        db.refresh(tmpl)
        return CertificateTemplateRead.model_validate(tmpl)

    @staticmethod
    def delete_template(db: Session, template_id: UUID, actor: User) -> None:
        tmpl = db.get(CertificateTemplate, template_id)
        if tmpl is None:
            raise HTTPException(
                status_code=404, detail="Certificate template not found."
            )
        used = db.scalar(
            select(Certificate.id).where(Certificate.template_id == template_id).limit(1)
        )
        if used is not None:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete a template referenced by existing certificates.",
            )
        name = tmpl.name
        db.delete(tmpl)
        _audit(
            db,
            actor,
            "certificate.template_deleted",
            "certificate_template",
            template_id,
            f"Certificate template deleted: {name}",
        )
        db.commit()

    # ---- Preview, Draft, Issue, Revoke, Reissue ----

    @staticmethod
    def preview_certificate(
        db: Session, body: CertificateCreateRequest
    ) -> CertificatePreview:
        institute = db.get(InstituteSetting, 1)
        _, _, student_name, course_name = _resolve_student_and_course(db, body)
        template, title_text, body_tpl, sig_name, sig_desig, footer = _resolve_template(
            db, body.template_id
        )
        issue_date = body.issue_date or datetime.now(UTC).date()
        sample_no = f"CERT-{issue_date.year}-PREVIEW"
        rendered_body = format_template_body(
            body_tpl,
            student_name=student_name,
            course_name=course_name,
            completion_date=body.completion_date,
            issue_date=issue_date,
            grade=body.grade,
            certificate_number=sample_no,
        )
        return CertificatePreview(
            certificate_number=sample_no,
            institute_name=institute.name if institute else settings.institute_name,
            institute_address=(
                institute.address if institute else settings.institute_address
            ),
            student_name=student_name,
            course_name=course_name,
            completion_date=body.completion_date,
            issue_date=issue_date,
            grade=body.grade,
            template_name=template.name if template else "Default",
            title_text=title_text,
            body_text=rendered_body,
            signatory_name=sig_name,
            signatory_designation=sig_desig,
            footer_text=footer,
            verification_url_preview=f"{settings.frontend_base_url.rstrip('/')}/verify-certificate?token=<generated-on-issue>",
        )

    @staticmethod
    def create_certificate(
        db: Session, body: CertificateCreateRequest, actor: User
    ) -> CertificateRead | CertificateIssuedResponse:
        student, course, student_name, course_name = _resolve_student_and_course(
            db, body
        )
        template, *_ = _resolve_template(db, body.template_id)
        now = datetime.now(UTC)
        issue_date = body.issue_date or now.date()
        cert_number = _next_certificate_number(db, issue_date.year)
        raw_token = secrets.token_urlsafe(32)

        cert = Certificate(
            certificate_number=cert_number,
            verification_token_hash=_hash_token(raw_token),
            student_id=student.id,
            course_id=course.id if course else None,
            enrolment_id=body.enrolment_id,
            template_id=template.id if template else None,
            student_name=student_name,
            course_name=course_name,
            issue_date=issue_date,
            completion_date=body.completion_date,
            grade=body.grade,
            status="issued" if body.issue_immediately else "draft",
            issued_at=now if body.issue_immediately else None,
            issued_by_id=actor.id if body.issue_immediately else None,
        )
        db.add(cert)
        db.flush()

        if body.issue_immediately:
            cert.pdf_storage_path = _generate_pdf_for_cert(db, cert, raw_token, now)
            _audit(
                db,
                actor,
                "certificate.issued",
                "certificate",
                cert.id,
                f"Certificate {cert.certificate_number} issued for {cert.student_name}",
            )
            db.commit()
            db.refresh(cert)
            return CertificateIssuedResponse(
                **_to_read(cert).model_dump(),
                verification_token=raw_token,
                verification_url=_verification_url(raw_token),
            )

        _audit(
            db,
            actor,
            "certificate.draft_created",
            "certificate",
            cert.id,
            f"Certificate draft {cert.certificate_number} created for {cert.student_name}",
        )
        db.commit()
        db.refresh(cert)
        return _to_read(cert)

    @staticmethod
    def issue_draft(
        db: Session, certificate_id: UUID, actor: User
    ) -> CertificateIssuedResponse:
        cert = db.get(Certificate, certificate_id)
        if cert is None:
            raise HTTPException(status_code=404, detail="Certificate not found.")
        if cert.status != "draft":
            raise HTTPException(
                status_code=409,
                detail=f"Only draft certificates can be issued (current status: '{cert.status}').",
            )
        now = datetime.now(UTC)
        raw_token = secrets.token_urlsafe(32)
        cert.verification_token_hash = _hash_token(raw_token)
        cert.status = "issued"
        cert.issued_at = now
        cert.issued_by_id = actor.id
        cert.pdf_storage_path = _generate_pdf_for_cert(db, cert, raw_token, now)
        _audit(
            db,
            actor,
            "certificate.issued",
            "certificate",
            cert.id,
            f"Certificate {cert.certificate_number} issued for {cert.student_name}",
        )
        db.commit()
        db.refresh(cert)
        return CertificateIssuedResponse(
            **_to_read(cert).model_dump(),
            verification_token=raw_token,
            verification_url=_verification_url(raw_token),
        )

    @staticmethod
    def revoke_certificate(
        db: Session, certificate_id: UUID, reason: str, actor: User
    ) -> CertificateRead:
        cert = db.get(Certificate, certificate_id)
        if cert is None:
            raise HTTPException(status_code=404, detail="Certificate not found.")
        if cert.status == "revoked":
            raise HTTPException(
                status_code=409, detail="Certificate is already revoked."
            )
        if cert.status == "draft":
            raise HTTPException(
                status_code=409,
                detail="Only issued certificates can be revoked.",
            )
        cert.status = "revoked"
        cert.revoked_at = datetime.now(UTC)
        cert.revoked_by_id = actor.id
        cert.revoke_reason = reason
        _audit(
            db,
            actor,
            "certificate.revoked",
            "certificate",
            cert.id,
            f"Certificate {cert.certificate_number} revoked: {reason}",
        )
        db.commit()
        db.refresh(cert)
        return _to_read(cert)

    @staticmethod
    def reissue_certificate(
        db: Session,
        certificate_id: UUID,
        body: CertificateReissueRequest,
        actor: User,
    ) -> CertificateIssuedResponse:
        original = db.get(Certificate, certificate_id)
        if original is None:
            raise HTTPException(status_code=404, detail="Certificate not found.")
        if original.status == "draft":
            raise HTTPException(
                status_code=409,
                detail="Issue the draft certificate before reissuing.",
            )

        now = datetime.now(UTC)
        if original.status == "issued":
            original.status = "revoked"
            original.revoked_at = now
            original.revoked_by_id = actor.id
            original.revoke_reason = f"Superseded by reissue: {body.reason}"

        new_number = _next_certificate_number(db, now.year)
        raw_token = secrets.token_urlsafe(32)
        new_cert = Certificate(
            certificate_number=new_number,
            verification_token_hash=_hash_token(raw_token),
            student_id=original.student_id,
            course_id=original.course_id,
            enrolment_id=original.enrolment_id,
            template_id=body.template_id or original.template_id,
            student_name=body.student_name or original.student_name,
            course_name=body.course_name or original.course_name,
            issue_date=now.date(),
            completion_date=body.completion_date or original.completion_date,
            grade=body.grade if body.grade is not None else original.grade,
            status="issued",
            issued_at=now,
            issued_by_id=actor.id,
            reissued_from_id=original.id,
        )
        db.add(new_cert)
        db.flush()
        new_cert.pdf_storage_path = _generate_pdf_for_cert(
            db, new_cert, raw_token, now
        )
        _audit(
            db,
            actor,
            "certificate.reissued",
            "certificate",
            new_cert.id,
            f"Certificate {new_number} reissued from {original.certificate_number}: {body.reason}",
        )
        db.commit()
        db.refresh(new_cert)
        return CertificateIssuedResponse(
            **_to_read(new_cert).model_dump(),
            verification_token=raw_token,
            verification_url=_verification_url(raw_token),
        )

    # ---- Queries & Secure Download ----

    @staticmethod
    def list_certificates(
        db: Session,
        *,
        search: str | None = None,
        status: str | None = None,
        student_id: UUID | None = None,
        course_id: UUID | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[CertificateListItem]:
        query = select(Certificate)
        count_query = select(func.count(Certificate.id))
        filters = []
        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    Certificate.certificate_number.ilike(like),
                    Certificate.student_name.ilike(like),
                    Certificate.course_name.ilike(like),
                )
            )
        if status:
            filters.append(Certificate.status == status)
        if student_id is not None:
            filters.append(Certificate.student_id == student_id)
        if course_id is not None:
            filters.append(Certificate.course_id == course_id)
        if filters:
            query = query.where(*filters)
            count_query = count_query.where(*filters)

        total = db.scalar(count_query) or 0
        rows = list(
            db.scalars(
                query.order_by(Certificate.created_at.desc(), Certificate.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return PaginatedResponse(
            items=[_to_list_item(c) for c in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=_total_pages(total, page_size),
        )

    @staticmethod
    def list_my_certificates(
        db: Session, actor: User
    ) -> list[CertificateListItem]:
        student = db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == actor.id)
        )
        if student is None:
            raise HTTPException(
                status_code=404, detail="No student profile is linked to this account."
            )
        rows = db.scalars(
            select(Certificate)
            .where(
                Certificate.student_id == student.id,
                Certificate.status == "issued",
            )
            .order_by(Certificate.issue_date.desc())
        ).all()
        return [_to_list_item(c) for c in rows]

    @staticmethod
    def get_certificate(
        db: Session, certificate_id: UUID, actor: User
    ) -> CertificateRead:
        cert = db.get(Certificate, certificate_id)
        if cert is None:
            raise HTTPException(status_code=404, detail="Certificate not found.")
        if Role(actor.role) is Role.STUDENT:
            me = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if me is None or cert.student_id != me.id or cert.status != "issued":
                raise HTTPException(
                    status_code=403,
                    detail="You do not have permission to view this certificate.",
                )
        return _to_read(cert)

    @staticmethod
    def get_download_path(
        db: Session, certificate_id: UUID, actor: User
    ) -> tuple[Certificate, Path]:
        cert = db.get(Certificate, certificate_id)
        if cert is None:
            raise HTTPException(status_code=404, detail="Certificate not found.")
        role = Role(actor.role)
        if role is Role.STUDENT:
            me = db.scalar(
                select(StudentProfile).where(StudentProfile.user_id == actor.id)
            )
            if me is None or cert.student_id != me.id:
                raise HTTPException(
                    status_code=403,
                    detail="You can only download your own certificates.",
                )
            if cert.status != "issued":
                raise HTTPException(
                    status_code=403,
                    detail="Only issued certificates are available for download.",
                )
        elif role not in {Role.SUPER_ADMIN, Role.ADMIN}:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to download this certificate.",
            )

        pdf_path = resolve_certificate_pdf_path(cert.pdf_storage_path)
        if pdf_path is None:
            raise HTTPException(
                status_code=404, detail="Certificate PDF file is not available."
            )
        return cert, pdf_path
