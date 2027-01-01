"""Tests for Phase 6: courses, batches, teachers, staff, students, and enrolments."""

from datetime import date
from decimal import Decimal
import re
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models.public import AuditLog
from app.models.user import Role, User

PASSWORD = "LocalTest-Passphrase-2030"
BASE = "/api/v1"


def _seed_user(sessions: sessionmaker[Any], role: Role, email: str | None = None) -> User:
    with sessions() as db:
        user = User(
            email=email or f"{role.value}@phase6.example.org",
            password_hash=hash_password(PASSWORD),
            role=role.value,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


async def _login(client: AsyncClient, user: User) -> str:
    response = await client.post(
        f"{BASE}/auth/login",
        json={"email": user.email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _course_payload(code: str = "DCA-101", title: str = "Diploma in Computer Applications") -> dict[str, Any]:
    return {
        "code": code,
        "title": title,
        "category": "Diploma",
        "short_description": "Practical office and computing foundation.",
        "description": "A comprehensive synthetic course covering computer fundamentals and office suites.",
        "duration": "6 months",
        "eligibility": "10th pass",
        "learning_outcomes": ["Use office tools", "Manage files safely"],
        "mode": "classroom",
        "fee_amount": "6000.00",
        "currency": "INR",
        "internship_available": False,
        "is_published": True,
        "modules": [
            {"title": "Fundamentals", "description": "Hardware and OS basics", "sort_order": 0},
            {"title": "Spreadsheets", "description": "Formulas and charts", "sort_order": 1},
        ],
    }


def _student_payload(
    adm: str = "CRAC-2026-001",
    name: str = "Asha Das",
    phone: str = "9876543210",
    user_id: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "admission_number": adm,
        "full_name": name,
        "guardian_name": "Ramesh Das",
        "phone": phone,
        "email": f"{adm.lower()}@example.org",
        "joining_date": "2026-01-10",
        "status": "active",
    }
    if user_id:
        payload["user_id"] = user_id
    payload.update(extra)
    return payload


@pytest.mark.anyio
async def test_course_crud_archive_rules_and_permissions(auth_context) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)
    student = _seed_user(sessions, Role.STUDENT)

    async with _client(app) as client:
        admin_tok = await _login(client, admin)
        acc_tok = await _login(client, accountant)
        stu_tok = await _login(client, student)

        # Student & accountant cannot create courses
        assert (
            await client.post(
                f"{BASE}/courses", json=_course_payload(), headers=_headers(acc_tok)
            )
        ).status_code == 403
        assert (
            await client.post(
                f"{BASE}/courses", json=_course_payload(), headers=_headers(stu_tok)
            )
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/courses", headers=_headers(stu_tok))
        ).status_code == 403

        # Admin creates course
        created = await client.post(
            f"{BASE}/courses", json=_course_payload(), headers=_headers(admin_tok)
        )
        assert created.status_code == 201
        course = created.json()
        assert course["code"] == "DCA-101"
        assert len(course["modules"]) == 2

        # Duplicate course code rejected
        dup = await client.post(
            f"{BASE}/courses",
            json=_course_payload(code="dca-101", title="Other Title"),
            headers=_headers(admin_tok),
        )
        assert dup.status_code == 409

        # Accountant can list courses with search and pagination
        listed = await client.get(
            f"{BASE}/courses",
            params={"search": "DCA", "page": 1, "page_size": 10},
            headers=_headers(acc_tok),
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        # Create a batch referencing course -> course cannot be hard-deleted
        batch = await client.post(
            f"{BASE}/batches",
            json={
                "code": "DCA-M1",
                "name": "DCA Morning 1",
                "course_id": course["id"],
                "start_date": "2026-02-01",
                "end_date": "2026-07-31",
                "schedule": "Mon-Fri 08:00-09:30",
                "capacity": 2,
            },
            headers=_headers(admin_tok),
        )
        assert batch.status_code == 201

        delete_blocked = await client.delete(
            f"{BASE}/courses/{course['id']}", headers=_headers(admin_tok)
        )
        assert delete_blocked.status_code == 409

        # Archiving unpublishes from public website
        archived = await client.post(
            f"{BASE}/courses/{course['id']}/archive", headers=_headers(admin_tok)
        )
        assert archived.status_code == 200
        assert archived.json()["status"] == "archived"
        assert archived.json()["is_published"] is False

        public_courses = await client.get(f"{BASE}/public/courses")
        assert public_courses.json() == []

        # Cannot publish an archived course without restoring
        republish_fail = await client.patch(
            f"{BASE}/courses/{course['id']}",
            json={"is_published": True},
            headers=_headers(admin_tok),
        )
        assert republish_fail.status_code == 409

        # Restore works
        restored = await client.post(
            f"{BASE}/courses/{course['id']}/restore", headers=_headers(admin_tok)
        )
        assert restored.status_code == 200
        assert restored.json()["status"] == "active"


@pytest.mark.anyio
async def test_create_generates_unique_crac_identifiers_for_academic_records(
    auth_context,
) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)

    async with _client(app) as client:
        token = await _login(client, admin)
        headers = _headers(token)

        course_payload = _course_payload()
        course_payload.pop("code")
        course = await client.post(
            f"{BASE}/courses", json=course_payload, headers=headers
        )
        assert course.status_code == 201
        course_code = course.json()["code"]
        assert re.fullmatch(r"CRS-CRAC-\d{4}-000001", course_code)

        second_course_payload = _course_payload(title="Office Productivity")
        second_course_payload.pop("code")
        second_course = await client.post(
            f"{BASE}/courses", json=second_course_payload, headers=headers
        )
        assert second_course.status_code == 201
        assert re.fullmatch(r"CRS-CRAC-\d{4}-000002", second_course.json()["code"])

        student_codes = []
        for name, phone in (("Asha Das", "9876543001"), ("Riya Sen", "9876543002")):
            student_payload = _student_payload("unused", name, phone)
            student_payload.pop("admission_number")
            response = await client.post(
                f"{BASE}/students", json=student_payload, headers=headers
            )
            assert response.status_code == 201
            student_codes.append(response.json()["admission_number"])
        assert re.fullmatch(r"ADM-CRAC-\d{4}-000001", student_codes[0])
        assert re.fullmatch(r"ADM-CRAC-\d{4}-000002", student_codes[1])

        teacher = await client.post(
            f"{BASE}/teachers",
            json={
                "full_name": "Priya Nair",
                "phone": "9876543003",
                "joining_date": "2026-01-01",
            },
            headers=headers,
        )
        assert teacher.status_code == 201
        assert re.fullmatch(
            r"TCH-CRAC-\d{4}-000001", teacher.json()["employee_code"]
        )

        staff = await client.post(
            f"{BASE}/staff",
            json={
                "full_name": "Kiran Patel",
                "phone": "9876543004",
                "joining_date": "2026-01-01",
            },
            headers=headers,
        )
        assert staff.status_code == 201
        assert re.fullmatch(
            r"STF-CRAC-\d{4}-000001", staff.json()["employee_code"]
        )

        batch = await client.post(
            f"{BASE}/batches",
            json={
                "name": "Morning Batch",
                "course_id": course.json()["id"],
                "start_date": "2026-02-01",
                "end_date": "2026-06-01",
                "schedule": "Mon-Wed",
            },
            headers=headers,
        )
        assert batch.status_code == 201
        assert re.fullmatch(r"BAT-CRAC-\d{4}-000001", batch.json()["code"])


@pytest.mark.anyio
async def test_student_unique_admission_duplicate_check_and_override(
    auth_context,
) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)

    async with _client(app) as client:
        admin_tok = await _login(client, admin)
        acc_tok = await _login(client, accountant)

        # Register first student
        first = await client.post(
            f"{BASE}/students",
            json=_student_payload("crac-2026-010", "Riya Sen", "9123456789"),
            headers=_headers(acc_tok),
        )
        assert first.status_code == 201
        assert first.json()["admission_number"] == "CRAC-2026-010"

        # Case-insensitive duplicate admission number blocked
        dup_adm = await client.post(
            f"{BASE}/students",
            json=_student_payload("CRAC-2026-010", "Other Person", "9000000001"),
            headers=_headers(admin_tok),
        )
        assert dup_adm.status_code == 409

        # Duplicate check endpoint detects normalized phone + name
        check = await client.get(
            f"{BASE}/students/check-duplicates",
            params={"full_name": "riya  sen", "phone": "+91 91234-56789"},
            headers=_headers(acc_tok),
        )
        assert check.status_code == 200
        assert check.json()["has_duplicates"] is True

        # Blocked by default on create
        dup_person = await client.post(
            f"{BASE}/students",
            json=_student_payload("CRAC-2026-011", "riya sen", "91234 56789"),
            headers=_headers(acc_tok),
        )
        assert dup_person.status_code == 409

        # Accountant cannot override duplicate check
        acc_override = await client.post(
            f"{BASE}/students",
            json=_student_payload(
                "CRAC-2026-011",
                "riya sen",
                "91234 56789",
                allow_duplicate=True,
                override_reason="Twins",
            ),
            headers=_headers(acc_tok),
        )
        assert acc_override.status_code == 403

        # Admin override requires reason
        no_reason = await client.post(
            f"{BASE}/students",
            json=_student_payload(
                "CRAC-2026-011", "riya sen", "91234 56789", allow_duplicate=True
            ),
            headers=_headers(admin_tok),
        )
        assert no_reason.status_code == 422

        # Admin override with reason succeeds and writes audit log
        ok_override = await client.post(
            f"{BASE}/students",
            json=_student_payload(
                "CRAC-2026-011",
                "riya sen",
                "91234 56789",
                allow_duplicate=True,
                override_reason="Confirmed separate sibling using shared phone",
            ),
            headers=_headers(admin_tok),
        )
        assert ok_override.status_code == 201

    with sessions() as db:
        actions = [a.action for a in db.query(AuditLog).all()]
        assert "student.duplicate_override" in actions


@pytest.mark.anyio
async def test_student_self_profile_links_unique_matching_email(auth_context) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    student_user = _seed_user(sessions, Role.STUDENT, "prajna@gmail.com")

    async with _client(app) as client:
        admin_token = await _login(client, admin)
        student_payload = _student_payload(
            "ADM-LINK-001",
            "Prajna Das",
            "9876543210",
            email="Prajna@gmail.com",
        )
        student_payload.pop("user_id", None)
        created = await client.post(
            f"{BASE}/students",
            json=student_payload,
            headers=_headers(admin_token),
        )
        assert created.status_code == 201
        assert created.json()["user_id"] is None

        student_token = await _login(client, student_user)
        profile = await client.get(
            f"{BASE}/students/me", headers=_headers(student_token)
        )
        assert profile.status_code == 200
        assert profile.json()["id"] == created.json()["id"]
        assert profile.json()["user_id"] == str(student_user.id)

    with sessions() as db:
        audit = db.scalar(
            select(AuditLog).where(AuditLog.action == "student.account_auto_linked")
        )
        assert audit is not None
        assert str(audit.entity_id) == created.json()["id"]


@pytest.mark.anyio
async def test_batch_capacity_override_and_archival_rules(auth_context) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)

    async with _client(app) as client:
        admin_tok = await _login(client, admin)
        acc_tok = await _login(client, accountant)

        course = (
            await client.post(
                f"{BASE}/courses", json=_course_payload(), headers=_headers(admin_tok)
            )
        ).json()
        batch = (
            await client.post(
                f"{BASE}/batches",
                json={
                    "code": "CAP-1",
                    "name": "Small Batch",
                    "course_id": course["id"],
                    "start_date": "2026-02-01",
                    "end_date": "2026-05-01",
                    "schedule": "MWF 10:00-11:30",
                    "capacity": 1,
                },
                headers=_headers(admin_tok),
            )
        ).json()

        s1 = (
            await client.post(
                f"{BASE}/students",
                json=_student_payload("S-001", "Student One", "9000000011"),
                headers=_headers(admin_tok),
            )
        ).json()
        s2 = (
            await client.post(
                f"{BASE}/students",
                json=_student_payload("S-002", "Student Two", "9000000022"),
                headers=_headers(admin_tok),
            )
        ).json()

        # Enrol s1 (fills batch) — default agreed_fee picks up course fee_amount
        e1 = await client.post(
            f"{BASE}/enrolments",
            json={"student_id": s1["id"], "batch_id": batch["id"]},
            headers=_headers(acc_tok),
        )
        assert e1.status_code == 201
        assert Decimal(e1.json()["agreed_fee"]) == Decimal("6000.00")

        # Duplicate enrolment blocked
        dup = await client.post(
            f"{BASE}/enrolments",
            json={"student_id": s1["id"], "batch_id": batch["id"]},
            headers=_headers(admin_tok),
        )
        assert dup.status_code == 409

        # Batch capacity check reports full
        cap = await client.get(
            f"{BASE}/batches/{batch['id']}/capacity", headers=_headers(acc_tok)
        )
        assert cap.json()["at_capacity"] is True
        assert cap.json()["available_slots"] == 0

        # Enrol s2 without override blocked
        full = await client.post(
            f"{BASE}/enrolments",
            json={"student_id": s2["id"], "batch_id": batch["id"]},
            headers=_headers(acc_tok),
        )
        assert full.status_code == 409

        # Accountant cannot override capacity
        acc_ov = await client.post(
            f"{BASE}/enrolments",
            json={
                "student_id": s2["id"],
                "batch_id": batch["id"],
                "capacity_override": True,
                "capacity_override_reason": "Trying override",
            },
            headers=_headers(acc_tok),
        )
        assert acc_ov.status_code == 403

        # Admin override succeeds with reason
        adm_ov = await client.post(
            f"{BASE}/enrolments",
            json={
                "student_id": s2["id"],
                "batch_id": batch["id"],
                "agreed_fee": "6000.00",
                "discount_amount": "500.00",
                "capacity_override": True,
                "capacity_override_reason": "Extra lab workstation added",
            },
            headers=_headers(admin_tok),
        )
        assert adm_ov.status_code == 201
        assert adm_ov.json()["capacity_override"] is True
        assert Decimal(adm_ov.json()["net_fee"]) == Decimal("5500.00")

        # Cannot reduce capacity below active enrolled (2)
        shrink = await client.patch(
            f"{BASE}/batches/{batch['id']}",
            json={"capacity": 1},
            headers=_headers(admin_tok),
        )
        assert shrink.status_code == 409

        # Cannot hard-delete batch or student with enrolments
        assert (
            await client.delete(
                f"{BASE}/batches/{batch['id']}", headers=_headers(admin_tok)
            )
        ).status_code == 409
        assert (
            await client.delete(
                f"{BASE}/students/{s1['id']}", headers=_headers(admin_tok)
            )
        ).status_code == 409

        # Withdraw s2 -> frees slot back to 1 active
        wd = await client.post(
            f"{BASE}/enrolments/{adm_ov.json()['id']}/withdraw",
            headers=_headers(admin_tok),
        )
        assert wd.status_code == 200
        assert wd.json()["status"] == "withdrawn"

        # Now capacity can be reduced to 1
        assert (
            await client.patch(
                f"{BASE}/batches/{batch['id']}",
                json={"capacity": 1},
                headers=_headers(admin_tok),
            )
        ).status_code == 200


@pytest.mark.anyio
async def test_role_isolation_teacher_student_and_staff_privacy(
    auth_context,
) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    teacher_user = _seed_user(sessions, Role.TEACHER, "t1@phase6.example.org")
    student1_user = _seed_user(sessions, Role.STUDENT, "s1@phase6.example.org")
    student2_user = _seed_user(sessions, Role.STUDENT, "s2@phase6.example.org")

    async with _client(app) as client:
        admin_tok = await _login(client, admin)
        t_tok = await _login(client, teacher_user)
        s1_tok = await _login(client, student1_user)

        course = (
            await client.post(
                f"{BASE}/courses", json=_course_payload(), headers=_headers(admin_tok)
            )
        ).json()
        teacher = (
            await client.post(
                f"{BASE}/teachers",
                json={
                    "employee_code": "EMP-T01",
                    "full_name": "Priya Nair",
                    "phone": "9876500001",
                    "email": "priya@internal.example.org",
                    "designation": "Senior Instructor",
                    "joining_date": "2025-05-01",
                    "address": "Private Staff Address",
                    "user_id": str(teacher_user.id),
                },
                headers=_headers(admin_tok),
            )
        ).json()
        staff = (
            await client.post(
                f"{BASE}/staff",
                json={
                    "employee_code": "EMP-S01",
                    "full_name": "Kiran Patel",
                    "phone": "9876500002",
                    "department": "Front Desk",
                    "joining_date": "2025-06-01",
                },
                headers=_headers(admin_tok),
            )
        ).json()
        assert staff["department"] == "Front Desk"

        b_assigned = (
            await client.post(
                f"{BASE}/batches",
                json={
                    "code": "B-T1",
                    "name": "Assigned Batch",
                    "course_id": course["id"],
                    "teacher_id": teacher["id"],
                    "start_date": "2026-02-01",
                    "end_date": "2026-06-01",
                    "schedule": "Mon-Wed",
                    "capacity": 10,
                },
                headers=_headers(admin_tok),
            )
        ).json()
        b_other = (
            await client.post(
                f"{BASE}/batches",
                json={
                    "code": "B-OTHER",
                    "name": "Other Batch",
                    "course_id": course["id"],
                    "start_date": "2026-02-01",
                    "end_date": "2026-06-01",
                    "schedule": "Tue-Thu",
                    "capacity": 10,
                },
                headers=_headers(admin_tok),
            )
        ).json()

        stu1 = (
            await client.post(
                f"{BASE}/students",
                json=_student_payload(
                    "STU-101", "Student Alpha", "9000111111", str(student1_user.id)
                ),
                headers=_headers(admin_tok),
            )
        ).json()
        stu2 = (
            await client.post(
                f"{BASE}/students",
                json=_student_payload(
                    "STU-102", "Student Beta", "9000222222", str(student2_user.id)
                ),
                headers=_headers(admin_tok),
            )
        ).json()

        await client.post(
            f"{BASE}/enrolments",
            json={"student_id": stu1["id"], "batch_id": b_assigned["id"]},
            headers=_headers(admin_tok),
        )
        e_other = (
            await client.post(
                f"{BASE}/enrolments",
                json={"student_id": stu2["id"], "batch_id": b_other["id"]},
                headers=_headers(admin_tok),
            )
        ).json()

        # Teacher sees ONLY assigned batch and Student Alpha
        t_batches = (
            await client.get(f"{BASE}/batches", headers=_headers(t_tok))
        ).json()
        assert [b["code"] for b in t_batches["items"]] == ["B-T1"]
        assert (
            await client.get(
                f"{BASE}/batches/{b_other['id']}", headers=_headers(t_tok)
            )
        ).status_code == 403

        t_students = (
            await client.get(f"{BASE}/students", headers=_headers(t_tok))
        ).json()
        assert [s["admission_number"] for s in t_students["items"]] == ["STU-101"]
        assert (
            await client.get(
                f"{BASE}/students/{stu2['id']}", headers=_headers(t_tok)
            )
        ).status_code == 403

        # Teacher cannot read all teachers or staff directories
        assert (
            await client.get(f"{BASE}/teachers", headers=_headers(t_tok))
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/staff", headers=_headers(t_tok))
        ).status_code == 403
        # Teacher CAN view own profile
        assert (
            await client.get(f"{BASE}/teachers/me", headers=_headers(t_tok))
        ).status_code == 200

        # Student sees ONLY own profile and enrolments; no staff/teacher personal data leaked
        me = await client.get(f"{BASE}/students/me", headers=_headers(s1_tok))
        assert me.status_code == 200
        me_data = me.json()
        assert me_data["admission_number"] == "STU-101"
        assert len(me_data["enrolments"]) == 1
        teacher_proj = me_data["enrolments"][0]["batch"]["teacher"]
        assert set(teacher_proj.keys()) == {"id", "full_name", "designation"}

        # Student cannot view other student, teachers list, or staff list
        assert (
            await client.get(f"{BASE}/students", headers=_headers(s1_tok))
        ).status_code == 403
        assert (
            await client.get(
                f"{BASE}/enrolments/{e_other['id']}", headers=_headers(s1_tok)
            )
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/teachers", headers=_headers(s1_tok))
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/staff", headers=_headers(s1_tok))
        ).status_code == 403

        # Student can update own permitted contact field
        patched = await client.patch(
            f"{BASE}/students/me",
            json={"alternate_phone": "9000999888"},
            headers=_headers(s1_tok),
        )
        assert patched.status_code == 200
        assert patched.json()["alternate_phone"] == "9000999888"

        # Teacher assigned to batch cannot be hard-deleted
        assert (
            await client.delete(
                f"{BASE}/teachers/{teacher['id']}", headers=_headers(admin_tok)
            )
        ).status_code == 409
