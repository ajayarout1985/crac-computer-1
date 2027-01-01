"""Phase 9 tests: templates, preview, unique cert #, PDF creation, revoke/reissue audit, public minimization, IDOR."""

from pathlib import Path
import re
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import hash_password
from app.models.public import AuditLog, Certificate
from app.models.user import Role, User
from app.services.certificate_renderer import resolve_certificate_pdf_path

PASSWORD = "LocalTest-Passphrase-2030"
BASE = "/api/v1"


def _seed_user(sessions: sessionmaker[Any], role: Role, email: str | None = None) -> User:
    with sessions() as db:
        user = User(
            email=email or f"{role.value}@cert.example.org",
            password_hash=hash_password(PASSWORD),
            role=role.value,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


async def _login(client: AsyncClient, user: User) -> str:
    r = await client.post(
        f"{BASE}/auth/login", json={"email": user.email, "password": PASSWORD}
    )
    assert r.status_code == 200
    return r.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.anyio
async def test_certificate_lifecycle_pdf_revocation_reissue_and_idor(
    auth_context: tuple[FastAPI, sessionmaker],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "storage_root", tmp_path)
    app, sessions = auth_context

    owner = _seed_user(sessions, Role.SUPER_ADMIN, "owner@cert.example.org")
    admin = _seed_user(sessions, Role.ADMIN, "admin@cert.example.org")
    teacher = _seed_user(sessions, Role.TEACHER, "teacher@cert.example.org")
    accountant = _seed_user(sessions, Role.ACCOUNTANT, "acc@cert.example.org")
    s1_user = _seed_user(sessions, Role.STUDENT, "s1@cert.example.org")
    s2_user = _seed_user(sessions, Role.STUDENT, "s2@cert.example.org")

    async with _client(app) as client:
        owner_tok = await _login(client, owner)
        adm_tok = await _login(client, admin)
        t_tok = await _login(client, teacher)
        acc_tok = await _login(client, accountant)
        s1_tok = await _login(client, s1_user)
        s2_tok = await _login(client, s2_user)

        # Seed course & two students
        course = (
            await client.post(
                f"{BASE}/courses",
                json={
                    "code": "CERT-101",
                    "title": "Certificate Course",
                    "category": "Certificate",
                    "short_description": "Synthetic course.",
                    "description": "Synthetic course for certificate testing.",
                    "duration": "3 months",
                    "eligibility": "Open",
                    "mode": "classroom",
                },
                headers=_headers(adm_tok),
            )
        ).json()
        stu1 = (
            await client.post(
                f"{BASE}/students",
                json={
                    "admission_number": "C-STU-1",
                    "full_name": "Meera Nair",
                    "phone": "9876540001",
                    "address": "Private Home Address",
                    "joining_date": "2026-01-01",
                    "user_id": str(s1_user.id),
                },
                headers=_headers(adm_tok),
            )
        ).json()
        stu2 = (
            await client.post(
                f"{BASE}/students",
                json={
                    "admission_number": "C-STU-2",
                    "full_name": "Rohan Das",
                    "phone": "9876540002",
                    "joining_date": "2026-01-01",
                    "user_id": str(s2_user.id),
                },
                headers=_headers(adm_tok),
            )
        ).json()

        # Admin cannot create template (super_admin only)
        tpl_payload = {
            "name": "Standard Completion",
            "title_text": "CERTIFICATE OF ACHIEVEMENT",
            "body_text": "Awarded to {student_name} for completing {course_name} with grade {grade}.",
            "signatory_name": "Director",
            "signatory_designation": "CRAC COMPUTER",
            "footer_text": "Issued by CRAC COMPUTER",
            "is_default": True,
        }
        assert (
            await client.post(
                f"{BASE}/certificates/templates",
                json=tpl_payload,
                headers=_headers(adm_tok),
            )
        ).status_code == 403

        tpl = await client.post(
            f"{BASE}/certificates/templates",
            json=tpl_payload,
            headers=_headers(owner_tok),
        )
        assert tpl.status_code == 201
        template_id = tpl.json()["id"]

        # Preview does NOT persist any certificate
        prev = await client.post(
            f"{BASE}/certificates/preview",
            json={
                "student_id": stu1["id"],
                "course_id": course["id"],
                "template_id": template_id,
                "grade": "A+",
            },
            headers=_headers(adm_tok),
        )
        assert prev.status_code == 200
        assert "Meera Nair" in prev.json()["body_text"]
        assert "A+" in prev.json()["body_text"]
        with sessions() as db:
            assert db.query(Certificate).count() == 0

        # Create draft (no PDF yet, cannot verify publicly, student cannot download)
        draft = await client.post(
            f"{BASE}/certificates",
            json={
                "student_id": stu1["id"],
                "course_id": course["id"],
                "template_id": template_id,
                "grade": "A",
                "issue_immediately": False,
            },
            headers=_headers(adm_tok),
        )
        assert draft.status_code == 201
        draft_data = draft.json()
        assert draft_data["status"] == "draft"
        assert draft_data["has_pdf"] is False
        assert "verification_token_hash" not in draft_data
        cert_id = draft_data["id"]

        # Template referenced by cert cannot be deleted (409)
        assert (
            await client.delete(
                f"{BASE}/certificates/templates/{template_id}",
                headers=_headers(owner_tok),
            )
        ).status_code == 409

        # Student cannot view or download draft
        assert (
            await client.get(
                f"{BASE}/certificates/{cert_id}/download", headers=_headers(s1_tok)
            )
        ).status_code == 403

        # Issue draft -> generates PDF with clickable verification URI + returns token ONCE
        issued = await client.post(
            f"{BASE}/certificates/{cert_id}/issue", headers=_headers(adm_tok)
        )
        assert issued.status_code == 200
        issued_data = issued.json()
        assert issued_data["status"] == "issued"
        assert re.fullmatch(
            r"CERT-CRAC-\d{4}-000001", issued_data["certificate_number"]
        )
        assert issued_data["has_pdf"] is True
        assert "verification_token_hash" not in issued_data
        token1 = issued_data["verification_token"]
        verify_url1 = issued_data["verification_url"]
        assert f"/verify-certificate?token={token1}" in verify_url1

        # Verify PDF file on disk & via secure student download
        dl = await client.get(
            f"{BASE}/certificates/{cert_id}/download", headers=_headers(s1_tok)
        )
        assert dl.status_code == 200
        assert dl.headers["content-type"] == "application/pdf"
        assert dl.headers["cache-control"] == "no-store"
        assert dl.headers["x-content-type-options"] == "nosniff"
        assert dl.content.startswith(b"%PDF-1.4")
        assert verify_url1.encode("latin-1") in dl.content

        # IDOR / RBAC checks on private file download & listing
        assert (
            await client.get(
                f"{BASE}/certificates/{cert_id}/download", headers=_headers(s2_tok)
            )
        ).status_code == 403
        assert (
            await client.get(
                f"{BASE}/certificates/{cert_id}", headers=_headers(s2_tok)
            )
        ).status_code == 403
        assert (
            await client.get(
                f"{BASE}/certificates/{cert_id}/download", headers=_headers(t_tok)
            )
        ).status_code == 403
        assert (
            await client.get(
                f"{BASE}/certificates/{cert_id}/download", headers=_headers(acc_tok)
            )
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/certificates", headers=_headers(s1_tok))
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/certificates/my", headers=_headers(s1_tok))
        ).json()[0]["id"] == cert_id
        assert (
            await client.get(f"{BASE}/certificates/my", headers=_headers(s2_tok))
        ).json() == []

        # Path traversal protection
        assert resolve_certificate_pdf_path("../secret.txt") is None
        assert resolve_certificate_pdf_path("certificates/../../secret.txt") is None

        # Public verification returns ONLY minimal approved fields
        pub_ok = await client.post(
            f"{BASE}/public/certificate-verification",
            json={"verification_token": token1},
        )
        assert pub_ok.status_code == 200
        assert pub_ok.headers["cache-control"] == "no-store"
        assert set(pub_ok.json().keys()) == {
            "valid",
            "certificate_number",
            "student_name",
            "course_name",
            "issue_date",
        }
        assert pub_ok.json()["valid"] is True
        assert pub_ok.json()["student_name"] == "Meera Nair"

        # Revoke certificate -> blocks public verification and student download
        rev = await client.post(
            f"{BASE}/certificates/{cert_id}/revoke",
            json={"reason": "Typo in grade reported"},
            headers=_headers(adm_tok),
        )
        assert rev.status_code == 200
        assert rev.json()["status"] == "revoked"

        pub_rev = await client.post(
            f"{BASE}/public/certificate-verification",
            json={"verification_token": token1},
        )
        assert pub_rev.json()["valid"] is False
        assert pub_rev.json()["student_name"] is None
        assert (
            await client.get(
                f"{BASE}/certificates/{cert_id}/download", headers=_headers(s1_tok)
            )
        ).status_code == 403

        # Reissue certificate -> creates new unique number/token linked to original
        reissued = await client.post(
            f"{BASE}/certificates/{cert_id}/reissue",
            json={"reason": "Corrected grade to A+", "grade": "A+"},
            headers=_headers(adm_tok),
        )
        assert reissued.status_code == 200
        r_data = reissued.json()
        assert r_data["certificate_number"] != issued_data["certificate_number"]
        assert re.fullmatch(
            r"CERT-CRAC-\d{4}-000002", r_data["certificate_number"]
        )
        assert r_data["reissued_from_id"] == cert_id
        assert r_data["grade"] == "A+"
        token2 = r_data["verification_token"]
        assert token2 != token1

        pub_reissued = await client.post(
            f"{BASE}/public/certificate-verification",
            json={"verification_token": token2},
        )
        assert pub_reissued.json()["valid"] is True

        # Ensure audit trail captured issue, revoke, reissue
        with sessions() as db:
            actions = {a.action for a in db.query(AuditLog).all()}
            assert {
                "certificate.template_created",
                "certificate.draft_created",
                "certificate.issued",
                "certificate.revoked",
                "certificate.reissued",
            } <= actions
            assert stu2["admission_number"] == "C-STU-2"
