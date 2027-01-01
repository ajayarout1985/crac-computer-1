"""Phase 9 certificate template, issuance, revocation, reissue, and secure download endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app.core.auth import DbSession, require_roles
from app.models.user import Role, User
from app.schemas.certificates import (
    CertificateCreateRequest,
    CertificateIssuedResponse,
    CertificateListItem,
    CertificatePreview,
    CertificateRead,
    CertificateReissueRequest,
    CertificateRevokeRequest,
    CertificateStatus,
    CertificateTemplateCreate,
    CertificateTemplateRead,
    CertificateTemplateUpdate,
)
from app.schemas.student import PaginatedResponse
from app.services.certificate_service import CertificateService

router = APIRouter(prefix="/certificates", tags=["certificates"])

AdminActor = Annotated[User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN))]
SuperAdminActor = Annotated[User, Depends(require_roles(Role.SUPER_ADMIN))]
DownloadActor = Annotated[
    User, Depends(require_roles(Role.SUPER_ADMIN, Role.ADMIN, Role.STUDENT))
]


# ---- Templates ----


@router.get("/templates", response_model=list[CertificateTemplateRead])
def list_templates(
    db: DbSession,
    _: AdminActor,
) -> list[CertificateTemplateRead]:
    return CertificateService.list_templates(db)


@router.post("/templates", response_model=CertificateTemplateRead, status_code=201)
def create_template(
    body: CertificateTemplateCreate,
    db: DbSession,
    actor: SuperAdminActor,
) -> CertificateTemplateRead:
    return CertificateService.create_template(db, body, actor)


@router.get("/templates/{template_id}", response_model=CertificateTemplateRead)
def get_template(
    template_id: UUID,
    db: DbSession,
    _: AdminActor,
) -> CertificateTemplateRead:
    return CertificateService.get_template(db, template_id)


@router.patch("/templates/{template_id}", response_model=CertificateTemplateRead)
def update_template(
    template_id: UUID,
    body: CertificateTemplateUpdate,
    db: DbSession,
    actor: SuperAdminActor,
) -> CertificateTemplateRead:
    return CertificateService.update_template(db, template_id, body, actor)


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(
    template_id: UUID,
    db: DbSession,
    actor: SuperAdminActor,
) -> None:
    CertificateService.delete_template(db, template_id, actor)


# ---- Student Portal (must precede /{certificate_id}) ----


@router.get("/my", response_model=list[CertificateListItem])
def list_my_certificates(
    db: DbSession,
    actor: DownloadActor,
) -> list[CertificateListItem]:
    return CertificateService.list_my_certificates(db, actor)


# ---- Preview, Draft, Issue, Revoke, Reissue ----


@router.post("/preview", response_model=CertificatePreview)
def preview_certificate(
    body: CertificateCreateRequest,
    db: DbSession,
    _: AdminActor,
) -> CertificatePreview:
    return CertificateService.preview_certificate(db, body)


@router.post(
    "",
    response_model=CertificateIssuedResponse | CertificateRead,
    status_code=201,
)
def create_certificate(
    body: CertificateCreateRequest,
    db: DbSession,
    actor: AdminActor,
) -> CertificateRead | CertificateIssuedResponse:
    return CertificateService.create_certificate(db, body, actor)


@router.post("/{certificate_id}/issue", response_model=CertificateIssuedResponse)
def issue_draft_certificate(
    certificate_id: UUID,
    db: DbSession,
    actor: AdminActor,
) -> CertificateIssuedResponse:
    return CertificateService.issue_draft(db, certificate_id, actor)


@router.post("/{certificate_id}/revoke", response_model=CertificateRead)
def revoke_certificate(
    certificate_id: UUID,
    body: CertificateRevokeRequest,
    db: DbSession,
    actor: AdminActor,
) -> CertificateRead:
    return CertificateService.revoke_certificate(db, certificate_id, body.reason, actor)


@router.post("/{certificate_id}/reissue", response_model=CertificateIssuedResponse)
def reissue_certificate(
    certificate_id: UUID,
    body: CertificateReissueRequest,
    db: DbSession,
    actor: AdminActor,
) -> CertificateIssuedResponse:
    return CertificateService.reissue_certificate(db, certificate_id, body, actor)


# ---- Search / List / Get / Secure PDF Download ----


@router.get("", response_model=PaginatedResponse[CertificateListItem])
def list_certificates(
    db: DbSession,
    _: AdminActor,
    search: Annotated[str | None, Query(max_length=120)] = None,
    status: CertificateStatus | None = None,
    student_id: UUID | None = None,
    course_id: UUID | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedResponse[CertificateListItem]:
    return CertificateService.list_certificates(
        db,
        search=search,
        status=status,
        student_id=student_id,
        course_id=course_id,
        page=page,
        page_size=page_size,
    )


@router.get("/{certificate_id}", response_model=CertificateRead)
def get_certificate(
    certificate_id: UUID,
    db: DbSession,
    actor: DownloadActor,
) -> CertificateRead:
    return CertificateService.get_certificate(db, certificate_id, actor)


@router.get("/{certificate_id}/download")
def download_certificate(
    certificate_id: UUID,
    db: DbSession,
    actor: DownloadActor,
) -> FileResponse:
    cert, pdf_path = CertificateService.get_download_path(db, certificate_id, actor)
    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        filename=f"{cert.certificate_number}.pdf",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
