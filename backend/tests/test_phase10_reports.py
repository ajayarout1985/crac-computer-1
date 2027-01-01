"""Phase 10 tests: date boundaries, refunds/reversals, cross-report reconciliation, CSV/PDF exports, RBAC."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import hash_password
from app.models.user import Role, User

PASSWORD = "LocalTest-Passphrase-2030"
BASE = "/api/v1"


def _seed_user(sessions: sessionmaker[Any], role: Role, email: str | None = None) -> User:
    with sessions() as db:
        user = User(
            email=email or f"{role.value}@rep.example.org",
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
async def test_reports_reconciliation_date_boundaries_refunds_and_exports(
    auth_context: tuple[FastAPI, sessionmaker],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "storage_root", tmp_path)
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)
    teacher = _seed_user(sessions, Role.TEACHER)
    student_user = _seed_user(sessions, Role.STUDENT)

    async with _client(app) as client:
        adm_tok = await _login(client, admin)
        acc_tok = await _login(client, accountant)
        t_tok = await _login(client, teacher)
        s_tok = await _login(client, student_user)
        today = datetime.now(UTC).date()
        pay_start_date = today - timedelta(days=2)
        pay_end_date = today - timedelta(days=1)
        pay_outside_date = today - timedelta(days=3)

        # Create 2 courses, 2 batches, 1 student enrolled in both
        c1 = (
            await client.post(
                f"{BASE}/courses",
                json={
                    "code": "REP-C1",
                    "title": "Course Alpha",
                    "category": "Diploma",
                    "short_description": "Synthetic alpha",
                    "description": "Synthetic alpha course description",
                    "duration": "6 months",
                    "eligibility": "Open",
                    "mode": "classroom",
                },
                headers=_headers(adm_tok),
            )
        ).json()
        c2 = (
            await client.post(
                f"{BASE}/courses",
                json={
                    "code": "REP-C2",
                    "title": "Course Beta",
                    "category": "Certificate",
                    "short_description": "Synthetic beta",
                    "description": "Synthetic beta course description",
                    "duration": "3 months",
                    "eligibility": "Open",
                    "mode": "online",
                },
                headers=_headers(adm_tok),
            )
        ).json()
        b1 = (
            await client.post(
                f"{BASE}/batches",
                json={
                    "code": "REP-B1",
                    "name": "Batch 1",
                    "course_id": c1["id"],
                    "start_date": "2026-01-01",
                    "end_date": "2026-06-30",
                    "schedule": "Mon-Fri",
                    "capacity": 20,
                },
                headers=_headers(adm_tok),
            )
        ).json()
        b2 = (
            await client.post(
                f"{BASE}/batches",
                json={
                    "code": "REP-B2",
                    "name": "Batch 2",
                    "course_id": c2["id"],
                    "start_date": "2026-01-01",
                    "end_date": "2026-03-31",
                    "schedule": "Sat-Sun",
                    "capacity": 20,
                },
                headers=_headers(adm_tok),
            )
        ).json()
        stu = (
            await client.post(
                f"{BASE}/students",
                json={
                    "admission_number": "REP-S1",
                    "full_name": "=HYPERLINK(\"bad\") Student",
                    "phone": "9876541111",
                    "joining_date": "2026-01-01",
                    "user_id": str(student_user.id),
                },
                headers=_headers(adm_tok),
            )
        ).json()

        e1 = (
            await client.post(
                f"{BASE}/enrolments",
                json={"student_id": stu["id"], "batch_id": b1["id"], "agreed_fee": "1000.00"},
                headers=_headers(adm_tok),
            )
        ).json()
        e2 = (
            await client.post(
                f"{BASE}/enrolments",
                json={"student_id": stu["id"], "batch_id": b2["id"], "agreed_fee": "500.00"},
                headers=_headers(adm_tok),
            )
        ).json()

        p1_plan = (
            await client.post(
                f"{BASE}/fees/plans",
                json={
                    "enrolment_id": e1["id"],
                    "course_fee": "1000.00",
                    "discount_amount": "100.00",
                    "discount_reason": "Early bird",
                    "plan_type": "installment",
                    "installments": [
                        {"label": "Inst 1", "due_date": "2026-01-10", "amount": "400.00"},
                        {"label": "Inst 2", "due_date": "2026-02-10", "amount": "500.00"},
                    ],
                },
                headers=_headers(adm_tok),
            )
        ).json()
        p2_plan = (
            await client.post(
                f"{BASE}/fees/plans",
                json={
                    "enrolment_id": e2["id"],
                    "course_fee": "500.00",
                    "plan_type": "full",
                    "first_due_date": "2026-01-20",
                },
                headers=_headers(adm_tok),
            )
        ).json()

        # Payment at exact start boundary — IN the two-day report window.
        pay_start = (
            await client.post(
                f"{BASE}/payments",
                json={
                    "enrolment_id": e1["id"],
                    "amount": "400.00",
                    "payment_method": "upi",
                    "reference_number": "UTR-START",
                    "paid_at": f"{pay_start_date.isoformat()}T00:00:00Z",
                    "allocations": [{"installment_id": p1_plan["installments"][0]["id"], "amount": "400.00"}],
                },
                headers=_headers(acc_tok),
            )
        ).json()

        # Payment at the end of the next day — IN the two-day report window.
        pay_end = (
            await client.post(
                f"{BASE}/payments",
                json={
                    "enrolment_id": e2["id"],
                    "amount": "300.00",
                    "payment_method": "cash",
                    "paid_at": f"{pay_end_date.isoformat()}T23:59:59Z",
                    "allocations": [{"installment_id": p2_plan["installments"][0]["id"], "amount": "300.00"}],
                },
                headers=_headers(acc_tok),
            )
        ).json()

        # Payment before the window — EXCLUDED from the two-day report.
        await client.post(
            f"{BASE}/payments",
            json={
                "enrolment_id": e1["id"],
                "amount": "200.00",
                "payment_method": "bank_transfer",
                "reference_number": "NEFT-OUT",
                "paid_at": f"{pay_outside_date.isoformat()}T23:59:59Z",
                "allocations": [{"installment_id": p1_plan["installments"][1]["id"], "amount": "200.00"}],
            },
            headers=_headers(acc_tok),
        )

        # Refund occurs today, so it is outside the two-day window but inside the wide range.
        adj = await client.post(
            f"{BASE}/payments/{pay_start['id']}/adjustments",
            json={
                "adjustment_type": "refund",
                "amount": "100.00",
                "reason": "Partial refund approved",
                "allocations": [{"installment_id": p1_plan["installments"][0]["id"], "amount": "100.00"}],
            },
            headers=_headers(adm_tok),
        )
        assert adj.status_code == 201
        assert pay_end["payment_method"] == "cash"

        # 1) Exact boundary check includes ONLY the 400 + 300 payments.
        daily_win = (
            await client.get(
                f"{BASE}/reports/collections/daily",
                params={
                    "date_from": pay_start_date.isoformat(),
                    "date_to": pay_end_date.isoformat(),
                },
                headers=_headers(acc_tok),
            )
        ).json()
        assert daily_win["totals"]["is_reconciled"] is True
        assert Decimal(daily_win["totals"]["gross_collections"]) == Decimal("700.00")
        assert Decimal(daily_win["totals"]["total_adjustments"]) == Decimal("0.00")
        assert Decimal(daily_win["totals"]["net_collections"]) == Decimal("700.00")
        assert len(daily_win["rows"]) == 2

        # 2) Wide range includes all three payments and the refund: gross 900 - refund 100 = net 800.
        wide_params = {
            "date_from": pay_outside_date.isoformat(),
            "date_to": today.isoformat(),
        }
        daily_all = (
            await client.get(
                f"{BASE}/reports/collections/daily",
                params=wide_params,
                headers=_headers(acc_tok),
            )
        ).json()
        methods = (
            await client.get(
                f"{BASE}/reports/payment-methods",
                params=wide_params,
                headers=_headers(acc_tok),
            )
        ).json()
        courses = (
            await client.get(
                f"{BASE}/reports/courses",
                params=wide_params,
                headers=_headers(acc_tok),
            )
        ).json()
        ledger = (
            await client.get(
                f"{BASE}/reports/students/{stu['id']}/ledger",
                headers=_headers(acc_tok),
            )
        ).json()

        # Cross-report reconciliation: ALL reports agree to the exact paisa!
        assert daily_all["totals"]["is_reconciled"] is True
        assert methods["totals"]["is_reconciled"] is True
        assert courses["totals"]["is_reconciled"] is True
        assert Decimal(daily_all["totals"]["gross_collections"]) == Decimal("900.00")
        assert Decimal(daily_all["totals"]["total_adjustments"]) == Decimal("100.00")
        assert Decimal(daily_all["totals"]["net_collections"]) == Decimal("800.00")
        assert sum(Decimal(r["net_amount"]) for r in methods["rows"]) == Decimal("800.00")
        assert sum(Decimal(r["net_amount"]) for r in courses["rows"]) == Decimal("800.00")
        assert Decimal(ledger["total_net_payable"]) == Decimal("1400.00")
        assert Decimal(ledger["net_collected"]) == Decimal("800.00")
        assert Decimal(ledger["outstanding_balance"]) == Decimal("600.00")
        assert Decimal(ledger["entries"][-1]["running_net_collected"]) == Decimal("800.00")

        # 3) Outstanding / Overdue report as of 2026-01-15: only inst1 (100 left after refund) is overdue
        overdue = (
            await client.get(
                f"{BASE}/reports/outstanding",
                params={"as_of_date": "2026-01-15", "overdue_only": "true"},
                headers=_headers(acc_tok),
            )
        ).json()
        assert Decimal(overdue["total_outstanding_amount"]) == Decimal("600.00")
        assert Decimal(overdue["total_overdue_amount"]) == Decimal("100.00")
        assert overdue["overdue_count"] == 1

        # 4) Adjustments & Discounts reports
        adjs = (
            await client.get(
                f"{BASE}/reports/adjustments", params=wide_params, headers=_headers(acc_tok)
            )
        ).json()
        assert adjs["count"] == 1
        assert Decimal(adjs["total_amount"]) == Decimal("100.00")

        discs = (
            await client.get(
                f"{BASE}/reports/discounts", params=wide_params, headers=_headers(acc_tok)
            )
        ).json()
        assert discs["count"] == 1
        assert Decimal(discs["total_discount_amount"]) == Decimal("100.00")

        # 5) CSV export neutralizes formula injection & PDF export is valid PDF 1.4
        csv_resp = await client.get(
            f"{BASE}/reports/outstanding/export",
            params={"format": "csv", "as_of_date": "2026-01-15"},
            headers=_headers(acc_tok),
        )
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "'=HYPERLINK" in csv_resp.text  # neutralized!

        pdf_resp = await client.get(
            f"{BASE}/reports/courses/export",
            params={"format": "pdf", **wide_params},
            headers=_headers(acc_tok),
        )
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert pdf_resp.content.startswith(b"%PDF-1.4")

        # 6) RBAC: teacher and student get 403
        assert (
            await client.get(f"{BASE}/reports/collections/daily", headers=_headers(t_tok))
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/reports/collections/daily", headers=_headers(s_tok))
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/reports/outstanding/export", headers=_headers(t_tok))
        ).status_code == 403
