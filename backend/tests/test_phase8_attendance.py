"""Phase 8 tests: attendance sessions/records, duplicate prevention, teacher scope, assessments/results, student views."""

from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models.user import Role, User

PASSWORD = "LocalTest-Passphrase-2030"
BASE = "/api/v1"


def _seed_user(sessions: sessionmaker[Any], role: Role, email: str | None = None) -> User:
    with sessions() as db:
        user = User(
            email=email or f"{role.value}@att.example.org",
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
async def test_attendance_duplicate_prevention_teacher_scope_and_student_view(
    auth_context,
) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)
    t1_user = _seed_user(sessions, Role.TEACHER, "t1@att.example.org")
    s1_user = _seed_user(sessions, Role.STUDENT, "s1@att.example.org")
    s2_user = _seed_user(sessions, Role.STUDENT, "s2@att.example.org")

    async with _client(app) as client:
        adm_tok = await _login(client, admin)
        acc_tok = await _login(client, accountant)
        t1_tok = await _login(client, t1_user)
        s1_tok = await _login(client, s1_user)
        s2_tok = await _login(client, s2_user)

        course = (
            await client.post(
                f"{BASE}/courses",
                json={
                    "code": "ATT-101",
                    "title": "Office Tools",
                    "category": "Certificate",
                    "short_description": "Synthetic course.",
                    "description": "Synthetic course for attendance tests.",
                    "duration": "3 months",
                    "eligibility": "Open",
                    "mode": "classroom",
                },
                headers=_headers(adm_tok),
            )
        ).json()
        teacher = (
            await client.post(
                f"{BASE}/teachers",
                json={
                    "full_name": "Teacher One",
                    "phone": "9876500011",
                    "joining_date": "2025-01-01",
                    "user_id": str(t1_user.id),
                },
                headers=_headers(adm_tok),
            )
        ).json()
        b_assigned = (
            await client.post(
                f"{BASE}/batches",
                json={
                    "code": "ATT-B1",
                    "name": "Assigned",
                    "course_id": course["id"],
                    "teacher_id": teacher["id"],
                    "start_date": "2026-01-01",
                    "end_date": "2026-04-01",
                    "schedule": "Mon-Fri",
                    "capacity": 20,
                },
                headers=_headers(adm_tok),
            )
        ).json()
        b_other = (
            await client.post(
                f"{BASE}/batches",
                json={
                    "code": "ATT-B2",
                    "name": "Unassigned",
                    "course_id": course["id"],
                    "start_date": "2026-01-01",
                    "end_date": "2026-04-01",
                    "schedule": "Sat-Sun",
                    "capacity": 20,
                },
                headers=_headers(adm_tok),
            )
        ).json()

        stu1 = (
            await client.post(
                f"{BASE}/students",
                json={
                    "admission_number": "ATT-S1",
                    "full_name": "Student One",
                    "phone": "9000011111",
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
                    "admission_number": "ATT-S2",
                    "full_name": "Student Two",
                    "phone": "9000022222",
                    "joining_date": "2026-01-01",
                    "user_id": str(s2_user.id),
                },
                headers=_headers(adm_tok),
            )
        ).json()

        await client.post(
            f"{BASE}/enrolments",
            json={"student_id": stu1["id"], "batch_id": b_assigned["id"]},
            headers=_headers(adm_tok),
        )
        await client.post(
            f"{BASE}/enrolments",
            json={"student_id": stu2["id"], "batch_id": b_other["id"]},
            headers=_headers(adm_tok),
        )

        # Accountant blocked from attendance management
        assert (
            await client.get(f"{BASE}/attendance/sessions", headers=_headers(acc_tok))
        ).status_code == 403

        # Teacher blocked from unassigned batch
        assert (
            await client.post(
                f"{BASE}/attendance/sessions",
                json={"batch_id": b_other["id"], "session_date": "2026-01-10"},
                headers=_headers(t1_tok),
            )
        ).status_code == 403

        # Duplicate student in payload rejected (422)
        dup_student = await client.post(
            f"{BASE}/attendance/sessions",
            json={
                "batch_id": b_assigned["id"],
                "session_date": "2026-01-10",
                "records": [
                    {"student_id": stu1["id"], "status": "present"},
                    {"student_id": stu1["id"], "status": "absent"},
                ],
            },
            headers=_headers(t1_tok),
        )
        assert dup_student.status_code == 422

        # Unenrolled student rejected (422)
        unenrolled = await client.post(
            f"{BASE}/attendance/sessions",
            json={
                "batch_id": b_assigned["id"],
                "session_date": "2026-01-10",
                "records": [{"student_id": stu2["id"], "status": "present"}],
            },
            headers=_headers(t1_tok),
        )
        assert unenrolled.status_code == 422

        # Create 4 sessions covering all 4 statuses: present, late, absent, excused
        s_day1 = await client.post(
            f"{BASE}/attendance/sessions",
            json={
                "batch_id": b_assigned["id"],
                "session_date": "2026-01-10",
                "topic": "Intro",
                "records": [{"student_id": stu1["id"], "status": "present"}],
            },
            headers=_headers(t1_tok),
        )
        assert s_day1.status_code == 201

        # Duplicate batch+date session blocked (409)
        dup_session = await client.post(
            f"{BASE}/attendance/sessions",
            json={
                "batch_id": b_assigned["id"],
                "session_date": "2026-01-10",
            },
            headers=_headers(t1_tok),
        )
        assert dup_session.status_code == 409

        for day, st in [
            ("2026-01-11", "late"),
            ("2026-01-12", "absent"),
            ("2026-01-13", "excused"),
        ]:
            r = await client.post(
                f"{BASE}/attendance/sessions",
                json={
                    "batch_id": b_assigned["id"],
                    "session_date": day,
                    "records": [{"student_id": stu1["id"], "status": st}],
                },
                headers=_headers(t1_tok),
            )
            assert r.status_code == 201

        # Student 1 views own attendance: present+late = 2/4 = 50.00%
        my_att = await client.get(f"{BASE}/attendance/my", headers=_headers(s1_tok))
        assert my_att.status_code == 200
        data = my_att.json()
        assert data["total_sessions"] == 4
        assert data["present_count"] == 1
        assert data["late_count"] == 1
        assert data["absent_count"] == 1
        assert data["excused_count"] == 1
        assert Decimal(data["attendance_percentage"]) == Decimal("50.00")

        # Student 2 CANNOT view Student 1's attendance
        assert (
            await client.get(
                f"{BASE}/attendance/students/{stu1['id']}", headers=_headers(s2_tok)
            )
        ).status_code == 403

        # Teacher cannot view Student 2's attendance (unassigned batch)
        assert (
            await client.get(
                f"{BASE}/attendance/students/{stu2['id']}", headers=_headers(t1_tok)
            )
        ).status_code == 403

        # ---- Assessments & Release Gate ----
        # Unassigned batch blocked
        assert (
            await client.post(
                f"{BASE}/assessments",
                json={
                    "batch_id": b_other["id"],
                    "title": "Blocked Quiz",
                    "max_marks": "50.00",
                    "assessment_date": "2026-01-15",
                },
                headers=_headers(t1_tok),
            )
        ).status_code == 403

        # Create unreleased assessment
        a1 = await client.post(
            f"{BASE}/assessments",
            json={
                "batch_id": b_assigned["id"],
                "title": "Midterm Practical",
                "assessment_type": "practical",
                "max_marks": "100.00",
                "pass_marks": "40.00",
                "assessment_date": "2026-01-15",
                "is_released": False,
            },
            headers=_headers(t1_tok),
        )
        assert a1.status_code == 201
        assessment_id = a1.json()["id"]

        # Marks exceeding max_marks rejected (422)
        over_marks = await client.put(
            f"{BASE}/assessments/{assessment_id}/results",
            json={
                "results": [
                    {
                        "student_id": stu1["id"],
                        "status": "graded",
                        "marks_obtained": "120.00",
                    }
                ]
            },
            headers=_headers(t1_tok),
        )
        assert over_marks.status_code == 422

        # Grade student
        graded = await client.put(
            f"{BASE}/assessments/{assessment_id}/results",
            json={
                "results": [
                    {
                        "student_id": stu1["id"],
                        "status": "graded",
                        "marks_obtained": "84.50",
                        "grade": "A",
                    }
                ]
            },
            headers=_headers(t1_tok),
        )
        assert graded.status_code == 200
        assert graded.json()["results"][0]["passed"] is True

        # Unreleased result MUST be hidden from student
        hidden = await client.get(
            f"{BASE}/assessments/my-results", headers=_headers(s1_tok)
        )
        assert hidden.status_code == 200
        assert hidden.json() == []

        # Release assessment -> now visible to student
        released = await client.patch(
            f"{BASE}/assessments/{assessment_id}",
            json={"is_released": True},
            headers=_headers(t1_tok),
        )
        assert released.status_code == 200

        visible = await client.get(
            f"{BASE}/assessments/my-results", headers=_headers(s1_tok)
        )
        assert visible.status_code == 200
        assert len(visible.json()) == 1
        assert Decimal(visible.json()[0]["marks_obtained"]) == Decimal("84.50")

        # Student 2 cannot access Student 1's results
        assert (
            await client.get(
                f"{BASE}/assessments/students/{stu1['id']}/results",
                headers=_headers(s2_tok),
            )
        ).status_code == 403
