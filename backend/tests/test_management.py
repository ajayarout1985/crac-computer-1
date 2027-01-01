from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_password
from app.models.public import Course, Enquiry
from app.models.user import Role, User

PASSWORD = "LocalTest-Passphrase-2030"
BASE = "/api/v1"


def _seed_user(sessions: sessionmaker[Any], role: Role) -> User:
    with sessions() as db:
        user = User(
            email=f"{role.value}@management.example.org",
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


def _course(*, published: bool) -> Course:
    slug = "visible" if published else "draft"
    return Course(
        code=f"COURSE-{slug}",
        slug=slug,
        title=f"Course {slug}",
        category="Synthetic",
        short_description="Synthetic course summary",
        description="Synthetic course details",
        duration="8 weeks",
        eligibility="Open",
        learning_outcomes=[],
        mode="classroom",
        fee_amount=Decimal("1000.00"),
        is_published=published,
        status="active",
    )


def _client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.anyio
async def test_dashboard_returns_only_real_role_scoped_metrics_and_date_range(
    auth_context,
) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)
    student = _seed_user(sessions, Role.STUDENT)
    with sessions() as db:
        db.add_all([_course(published=True), _course(published=False)])
        db.add(
            Enquiry(
                full_name="Synthetic Visitor",
                phone="9876543210",
                message="Please share course details.",
                privacy_consent_at=datetime(2026, 12, 21, 12, tzinfo=UTC),
                created_at=datetime(2026, 12, 21, 12, tzinfo=UTC),
            )
        )
        db.commit()

    async with _client(app) as client:
        admin_token = await _login(client, admin)
        accountant_token = await _login(client, accountant)
        student_token = await _login(client, student)
        params = {"date_from": "2026-12-21", "date_to": "2026-12-21"}
        admin_response = await client.get(
            f"{BASE}/dashboard/summary",
            headers={"Authorization": f"Bearer {admin_token}"},
            params=params,
        )
        accountant_response = await client.get(
            f"{BASE}/dashboard/summary",
            headers={"Authorization": f"Bearer {accountant_token}"},
            params=params,
        )
        student_response = await client.get(
            f"{BASE}/dashboard/summary",
            headers={"Authorization": f"Bearer {student_token}"},
            params=params,
        )
        invalid_range = await client.get(
            f"{BASE}/dashboard/summary",
            headers={"Authorization": f"Bearer {admin_token}"},
            params={"date_from": "2026-12-22", "date_to": "2026-12-21"},
        )

    admin_metrics = {
        item["key"]: item["value"] for item in admin_response.json()["metrics"]
    }
    accountant_metrics = {
        item["key"]: item["value"]
        for item in accountant_response.json()["metrics"]
    }
    student_metrics = {
        item["key"]: item["value"] for item in student_response.json()["metrics"]
    }
    assert admin_response.status_code == 200
    assert admin_metrics["active_courses"] == 2
    assert admin_metrics["new_enquiries"] == 1
    assert admin_metrics["active_accounts"] == 3
    assert accountant_metrics == {"new_enquiries": 1}
    assert student_metrics == {"published_courses": 1}
    assert admin_response.json()["activity"][0]["summary"] == "New enquiry received"
    assert invalid_range.status_code == 422


@pytest.mark.anyio
async def test_settings_are_super_admin_editable_and_publicly_reflected(
    auth_context,
) -> None:
    app, sessions = auth_context
    owner = _seed_user(sessions, Role.SUPER_ADMIN)
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)
    payload = {
        "name": "CRAC COMPUTER",
        "address": "Agarapada, Bhadrak – 756115, Odisha, India",
        "phone": None,
        "email": None,
        "website": "https://crac.example.org",
    }
    async with _client(app) as client:
        owner_token = await _login(client, owner)
        admin_token = await _login(client, admin)
        accountant_token = await _login(client, accountant)
        saved = await client.put(
            f"{BASE}/settings/institute",
            headers={"Authorization": f"Bearer {owner_token}"},
            json=payload,
        )
        public_settings = await client.get(f"{BASE}/public/institute")
        admin_update = await client.put(
            f"{BASE}/settings/institute",
            headers={"Authorization": f"Bearer {admin_token}"},
            json=payload,
        )
        accountant_read = await client.get(
            f"{BASE}/settings/institute",
            headers={"Authorization": f"Bearer {accountant_token}"},
        )
        audit = await client.get(
            f"{BASE}/audit",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        forbidden_audit = await client.get(
            f"{BASE}/audit",
            headers={"Authorization": f"Bearer {accountant_token}"},
        )

    assert saved.status_code == 200
    assert saved.json()["website"] == payload["website"]
    assert public_settings.json()["website"] == payload["website"]
    assert admin_update.status_code == 403
    assert accountant_read.status_code == 403
    assert forbidden_audit.status_code == 403
    assert audit.status_code == 200
    assert audit.json()[0]["action"] == "institute.settings.updated"
    assert audit.json()[0]["summary"] == "Institute profile updated"


@pytest.mark.anyio
async def test_dashboard_analytics_live_totals_rbac_and_empty_state(
    auth_context,
) -> None:
    from app.models.attendance import AttendanceRecord, AttendanceSession
    from app.models.finance import Payment, PaymentAdjustment
    from app.models.public import Certificate
    from app.models.student import Batch, BatchStudent, StudentProfile, TeacherProfile

    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)
    teacher_user = _seed_user(sessions, Role.TEACHER)
    student_user = _seed_user(sessions, Role.STUDENT)

    # First verify clean empty-data response has zero fake values
    async with _client(app) as client:
        admin_token = await _login(client, admin)
        empty_resp = await client.get(
            f"{BASE}/dashboard/analytics",
            headers={"Authorization": f"Bearer {admin_token}"},
            params={"period": "this_month"},
        )
    assert empty_resp.status_code == 200
    empty_data = empty_resp.json()
    empty_kpis = {item["key"]: item["value"] for item in empty_data["kpis"]}
    assert empty_kpis["total_students"] == 0
    assert empty_kpis["courses_offered"] == 0
    assert empty_kpis["total_collections"] == "₹0"
    assert empty_kpis["certificates_issued"] == 0
    assert empty_data["category_breakdown"] == []
    assert empty_data["top_courses"] == []
    assert empty_data["recent_activities"] == []

    # Seed realistic data across current and previous windows
    today = datetime.now(UTC).date()
    month_start = today.replace(day=1)
    prev_day = month_start - date.resolution
    now_dt = datetime.combine(today, datetime.min.time(), tzinfo=UTC)
    prev_dt = datetime.combine(prev_day, datetime.min.time(), tzinfo=UTC)

    with sessions() as db:
        course_py = Course(
            code="PY-101",
            slug="python-basics",
            title="Python Basics",
            category="Programming",
            short_description="Python intro",
            description="Python details",
            duration="8 weeks",
            eligibility="Open",
            learning_outcomes=[],
            mode="classroom",
            fee_amount=Decimal("5000.00"),
            is_published=True,
            status="active",
        )
        course_wd = Course(
            code="WD-101",
            slug="web-design",
            title="Web Design",
            category="Web Development",
            short_description="Web intro",
            description="Web details",
            duration="8 weeks",
            eligibility="Open",
            learning_outcomes=[],
            mode="classroom",
            fee_amount=Decimal("4000.00"),
            is_published=True,
            status="active",
        )
        teacher = TeacherProfile(
            user_id=teacher_user.id,
            employee_code="TCH-001",
            full_name="Test Teacher",
            phone="9000000001",
            joining_date=today,
        )
        student_one = StudentProfile(
            user_id=student_user.id,
            admission_number="ADM-001",
            full_name="Asha Verma",
            phone="9000000002",
            joining_date=today,
        )
        student_two = StudentProfile(
            admission_number="ADM-002",
            full_name="Bikash Das",
            phone="9000000003",
            joining_date=today,
        )
        student_archived = StudentProfile(
            admission_number="ADM-003",
            full_name="Archived Student",
            phone="9000000004",
            joining_date=today,
            is_archived=True,
        )
        db.add_all([course_py, course_wd, teacher, student_one, student_two, student_archived])
        db.flush()

        batch_py = Batch(
            code="BAT-PY-1",
            name="Python Morning",
            course_id=course_py.id,
            teacher_id=teacher.id,
            start_date=month_start,
            end_date=today,
            schedule="Mon-Fri 9AM",
            capacity=20,
            status="active",
        )
        batch_wd = Batch(
            code="BAT-WD-1",
            name="Web Evening",
            course_id=course_wd.id,
            teacher_id=None,
            start_date=month_start,
            end_date=today,
            schedule="Mon-Fri 5PM",
            capacity=20,
            status="active",
        )
        db.add_all([batch_py, batch_wd])
        db.flush()

        enr_1 = BatchStudent(
            batch_id=batch_py.id,
            student_id=student_one.id,
            enrolment_date=today,
            status="active",
            agreed_fee=Decimal("5000.00"),
            discount_amount=Decimal("0.00"),
        )
        enr_2 = BatchStudent(
            batch_id=batch_py.id,
            student_id=student_two.id,
            enrolment_date=today,
            status="active",
            agreed_fee=Decimal("5000.00"),
            discount_amount=Decimal("0.00"),
        )
        enr_3 = BatchStudent(
            batch_id=batch_wd.id,
            student_id=student_two.id,
            enrolment_date=today,
            status="active",
            agreed_fee=Decimal("4000.00"),
            discount_amount=Decimal("0.00"),
        )
        db.add_all([enr_1, enr_2, enr_3])
        db.flush()

        # Payments: ₹5,000 in current month - ₹1,000 refund = ₹4,000 net; ₹2,000 in previous month (+100% delta)
        pay_cur = Payment(
            payment_number="PAY-2026-000001",
            enrolment_id=enr_1.id,
            student_id=student_one.id,
            amount=Decimal("5000.00"),
            payment_method="upi",
            paid_at=now_dt,
            status="posted",
        )
        pay_prev = Payment(
            payment_number="PAY-2026-000002",
            enrolment_id=enr_2.id,
            student_id=student_two.id,
            amount=Decimal("2000.00"),
            payment_method="cash",
            paid_at=prev_dt,
            status="posted",
        )
        db.add_all([pay_cur, pay_prev])
        db.flush()
        db.add(
            PaymentAdjustment(
                adjustment_number="ADJ-2026-000001",
                original_payment_id=pay_cur.id,
                adjustment_type="refund",
                amount=Decimal("1000.00"),
                reason="Fee adjustment",
                occurred_at=now_dt,
            )
        )
        db.add(
            Certificate(
                certificate_number="CERT-2026-000001",
                verification_token_hash="a" * 64,
                student_id=student_one.id,
                course_id=course_py.id,
                enrolment_id=enr_1.id,
                student_name=student_one.full_name,
                course_name=course_py.title,
                issue_date=today,
                status="issued",
                issued_at=now_dt,
            )
        )
        sess = AttendanceSession(
            batch_id=batch_py.id,
            session_date=today,
            topic="Intro",
            taken_by_id=teacher_user.id,
        )
        db.add(sess)
        db.flush()
        db.add(
            AttendanceRecord(
                session_id=sess.id,
                student_id=student_one.id,
                status="present",
                marked_by_id=teacher_user.id,
            )
        )
        db.add(
            Enquiry(
                full_name="Public Prospect",
                phone="9876543210",
                message="Tell me more",
                privacy_consent_at=now_dt,
                created_at=now_dt,
            )
        )
        db.commit()

    async with _client(app) as client:
        admin_token = await _login(client, admin)
        accountant_token = await _login(client, accountant)
        teacher_token = await _login(client, teacher_user)
        student_token = await _login(client, student_user)

        admin_resp = await client.get(
            f"{BASE}/dashboard/analytics",
            headers={"Authorization": f"Bearer {admin_token}"},
            params={"period": "this_month"},
        )
        last_month_resp = await client.get(
            f"{BASE}/dashboard/analytics",
            headers={"Authorization": f"Bearer {admin_token}"},
            params={"period": "last_month"},
        )
        accountant_resp = await client.get(
            f"{BASE}/dashboard/analytics",
            headers={"Authorization": f"Bearer {accountant_token}"},
            params={"period": "this_month"},
        )
        teacher_resp = await client.get(
            f"{BASE}/dashboard/analytics",
            headers={"Authorization": f"Bearer {teacher_token}"},
            params={"period": "this_month"},
        )
        student_resp = await client.get(
            f"{BASE}/dashboard/analytics",
            headers={"Authorization": f"Bearer {student_token}"},
            params={"period": "this_month"},
        )

    assert admin_resp.status_code == 200
    a_data = admin_resp.json()
    a_kpis = {item["key"]: item for item in a_data["kpis"]}
    assert a_kpis["total_students"]["value"] == 2  # excludes archived
    assert a_kpis["courses_offered"]["value"] == 2
    assert a_kpis["total_collections"]["value"] == "₹4,000"  # 5000 - 1000 refund
    assert a_kpis["total_collections"]["delta_percent"] == 100.0  # vs 2000 prev month
    assert a_kpis["certificates_issued"]["value"] == 1
    assert a_data["total_enrolled_students"] == 2
    assert len(a_data["collection_trend"]) == 4
    assert a_data["top_courses"][0]["course_code"] == "PY-101"
    assert a_data["top_courses"][0]["enrolled_count"] == 2
    assert a_data["can_view_finance"] is True
    assert a_data["can_view_audit"] is True

    # Last month switch shows ₹2,000 net collections
    lm_kpis = {item["key"]: item["value"] for item in last_month_resp.json()["kpis"]}
    assert lm_kpis["total_collections"] == "₹2,000"

    # Accountant sees finance, NOT audit
    acc_data = accountant_resp.json()
    assert acc_data["can_view_finance"] is True
    assert acc_data["can_view_audit"] is False
    assert all(ev["kind"] != "audit" for ev in acc_data["recent_activities"])

    # Teacher sees assigned batch scope ONLY, zero finance
    t_data = teacher_resp.json()
    assert t_data["can_view_finance"] is False
    assert t_data["collection_trend"] is None
    assert all(ev["kind"] == "attendance" for ev in t_data["recent_activities"])
    t_kpis = {item["key"]: item["value"] for item in t_data["kpis"]}
    assert t_kpis["assigned_batches"] == 1
    assert t_kpis["assigned_students"] == 2

    # Student sees own data ONLY, zero finance, no other students' names
    s_data = student_resp.json()
    assert s_data["can_view_finance"] is False
    assert s_data["collection_trend"] is None
    assert s_data["category_breakdown"] == []
    assert s_data["top_courses"] == []
    s_kpis = {item["key"]: item["value"] for item in s_data["kpis"]}
    assert s_kpis["active_enrolments"] == 1
    assert s_kpis["my_certificates"] == 1
    assert s_kpis["attendance_present"] == 1
    assert all("Bikash" not in ev["summary"] for ev in s_data["recent_activities"])
    assert all("Prospect" not in ev["summary"] for ev in s_data["recent_activities"])
    assert all("Payment" not in ev["summary"] for ev in s_data["recent_activities"])
