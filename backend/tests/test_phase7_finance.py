"""Phase 7 tests: Decimal precision, immutability, idempotency, over-allocation, reconciliation, PDF receipts, RBAC."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import re
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import hash_password
from app.models.finance import Payment, PaymentAllocation, Receipt
from app.models.user import Role, User

PASSWORD = "LocalTest-Passphrase-2030"
BASE = "/api/v1"


def _seed_user(sessions: sessionmaker[Any], role: Role, email: str | None = None) -> User:
    with sessions() as db:
        user = User(
            email=email or f"{role.value}@finance.example.org",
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


def _headers(token: str, **extra: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", **extra}


def _client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _setup_enrolment(
    client: AsyncClient,
    admin_tok: str,
    *,
    adm: str,
    student_user_id: str | None = None,
    course_code: str = "PGDCA-101",
    batch_code: str = "PGDCA-B1",
) -> tuple[dict[str, Any], dict[str, Any]]:
    c_resp = await client.post(
        f"{BASE}/courses",
        json={
            "code": course_code,
            "title": f"Course {course_code}",
            "category": "Diploma",
            "short_description": "Synthetic course for fee tests.",
            "description": "Synthetic course description used only in automated tests.",
            "duration": "6 months",
            "eligibility": "12th pass",
            "mode": "classroom",
            "fee_amount": "1000.00",
        },
        headers=_headers(admin_tok),
    )
    assert c_resp.status_code == 201
    b_resp = await client.post(
        f"{BASE}/batches",
        json={
            "code": batch_code,
            "name": f"Batch {batch_code}",
            "course_id": c_resp.json()["id"],
            "start_date": "2026-01-01",
            "end_date": "2026-06-30",
            "schedule": "Mon-Fri",
            "capacity": 20,
        },
        headers=_headers(admin_tok),
    )
    assert b_resp.status_code == 201
    student_payload: dict[str, Any] = {
        "admission_number": adm,
        "full_name": f"Student {adm}",
        "phone": f"98765{abs(hash(adm)) % 100000:05d}",
        "joining_date": "2026-01-05",
    }
    if student_user_id:
        student_payload["user_id"] = student_user_id
    s_resp = await client.post(
        f"{BASE}/students", json=student_payload, headers=_headers(admin_tok)
    )
    assert s_resp.status_code == 201
    e_resp = await client.post(
        f"{BASE}/enrolments",
        json={
            "student_id": s_resp.json()["id"],
            "batch_id": b_resp.json()["id"],
            "agreed_fee": "1000.00",
        },
        headers=_headers(admin_tok),
    )
    assert e_resp.status_code == 201
    return s_resp.json(), e_resp.json()


@pytest.mark.anyio
async def test_decimal_schedule_discounts_and_reject_tampered_payloads(
    auth_context,
) -> None:
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)

    async with _client(app) as client:
        tok = await _login(client, admin)
        _, enrolment = await _setup_enrolment(client, tok, adm="FIN-001")

        # Discount without reason must fail validation
        no_reason = await client.post(
            f"{BASE}/fees/plans",
            json={
                "enrolment_id": enrolment["id"],
                "course_fee": "1000.00",
                "discount_amount": "100.00",
                "plan_type": "full",
            },
            headers=_headers(tok),
        )
        assert no_reason.status_code == 422

        # Browser-supplied balance / paid_amount must be rejected (extra="forbid")
        tampered = await client.post(
            f"{BASE}/fees/plans",
            json={
                "enrolment_id": enrolment["id"],
                "course_fee": "1000.00",
                "balance": "0.00",
                "plan_type": "full",
            },
            headers=_headers(tok),
        )
        assert tampered.status_code == 422

        # Split INR 1000.00 across 3 installments -> exact Decimal sum (333.34 + 333.33 + 333.33)
        plan_resp = await client.post(
            f"{BASE}/fees/plans",
            json={
                "enrolment_id": enrolment["id"],
                "course_fee": "900.00",
                "admission_fee": "200.00",
                "discount_amount": "100.00",
                "discount_reason": "Merit scholarship",
                "plan_type": "installment",
                "installment_count": 3,
                "first_due_date": "2026-01-10",
            },
            headers=_headers(tok),
        )
        assert plan_resp.status_code == 201
        plan = plan_resp.json()
        amounts = [Decimal(i["amount"]) for i in plan["installments"]]
        assert amounts == [Decimal("333.34"), Decimal("333.33"), Decimal("333.33")]
        assert sum(amounts) == Decimal("1000.00")
        assert Decimal(plan["gross_fee"]) == Decimal("1100.00")
        assert Decimal(plan["net_payable"]) == Decimal("1000.00")
        assert Decimal(plan["outstanding_balance"]) == Decimal("1000.00")

        # Duplicate fee plan for same enrolment blocked
        dup = await client.post(
            f"{BASE}/fees/plans",
            json={
                "enrolment_id": enrolment["id"],
                "course_fee": "1000.00",
                "plan_type": "full",
            },
            headers=_headers(tok),
        )
        assert dup.status_code == 409


@pytest.mark.anyio
async def test_partial_payments_over_allocation_idempotency_and_reconciliation(
    auth_context, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "storage_root", tmp_path)
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    accountant = _seed_user(sessions, Role.ACCOUNTANT)

    async with _client(app) as client:
        adm_tok = await _login(client, admin)
        acc_tok = await _login(client, accountant)
        student, enrolment = await _setup_enrolment(client, adm_tok, adm="FIN-002")

        plan = (
            await client.post(
                f"{BASE}/fees/plans",
                json={
                    "enrolment_id": enrolment["id"],
                    "course_fee": "1000.00",
                    "plan_type": "installment",
                    "installments": [
                        {"label": "Part 1", "due_date": "2026-01-01", "amount": "400.00"},
                        {"label": "Part 2", "due_date": "2026-02-01", "amount": "600.00"},
                    ],
                },
                headers=_headers(acc_tok),
            )
        ).json()
        inst1, inst2 = plan["installments"]

        # Reject card-number-like reference
        card_ref = await client.post(
            f"{BASE}/payments",
            json={
                "enrolment_id": enrolment["id"],
                "amount": "100.00",
                "payment_method": "card",
                "reference_number": "4111 1111 1111 1111",
                "allocations": [{"installment_id": inst1["id"], "amount": "100.00"}],
            },
            headers=_headers(acc_tok),
        )
        assert card_ref.status_code == 422

        # Reject mismatched allocation sum
        mismatch = await client.post(
            f"{BASE}/payments",
            json={
                "enrolment_id": enrolment["id"],
                "amount": "200.00",
                "payment_method": "cash",
                "allocations": [{"installment_id": inst1["id"], "amount": "150.00"}],
            },
            headers=_headers(acc_tok),
        )
        assert mismatch.status_code == 422

        # Reject over-allocation against installment
        over_alloc = await client.post(
            f"{BASE}/payments",
            json={
                "enrolment_id": enrolment["id"],
                "amount": "450.00",
                "payment_method": "upi",
                "reference_number": "UTR-OVER-1",
                "allocations": [{"installment_id": inst1["id"], "amount": "450.00"}],
            },
            headers=_headers(acc_tok),
        )
        assert over_alloc.status_code == 409

        # Partial payment with Idempotency-Key
        payload = {
            "enrolment_id": enrolment["id"],
            "amount": "250.00",
            "payment_method": "upi",
            "reference_number": "UTR-2026-001",
            "allocations": [{"installment_id": inst1["id"], "amount": "250.00"}],
        }
        p1 = await client.post(
            f"{BASE}/payments",
            json=payload,
            headers=_headers(acc_tok, **{"Idempotency-Key": "idem-pay-001"}),
        )
        assert p1.status_code == 201
        p1_data = p1.json()
        assert re.fullmatch(r"PAY-CRAC-\d{4}-000001", p1_data["payment_number"])
        assert p1_data["receipt"] is not None
        assert re.fullmatch(
            r"REC-CRAC-\d{4}-000001", p1_data["receipt"]["receipt_number"]
        )
        assert Decimal(p1_data["receipt"]["balance_after_payment"]) == Decimal("750.00")

        # Duplicate request with same Idempotency-Key & payload returns original (no double charge)
        replay = await client.post(
            f"{BASE}/payments",
            json=payload,
            headers=_headers(acc_tok, **{"Idempotency-Key": "idem-pay-001"}),
        )
        assert replay.status_code == 200
        assert replay.json()["id"] == p1_data["id"]
        assert replay.json()["idempotent_replay"] is True

        # Same Idempotency-Key with DIFFERENT payload is rejected (409)
        conflict = await client.post(
            f"{BASE}/payments",
            json={**payload, "amount": "200.00", "allocations": [{"installment_id": inst1["id"], "amount": "200.00"}]},
            headers=_headers(acc_tok, **{"Idempotency-Key": "idem-pay-001"}),
        )
        assert conflict.status_code == 409

        # Receipt PDF downloads cleanly and is valid PDF 1.4
        pdf_resp = await client.get(
            f"{BASE}/receipts/{p1_data['receipt']['id']}/download",
            headers=_headers(acc_tok),
        )
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert pdf_resp.content.startswith(b"%PDF-1.4")

        # Second payment split across inst1 remainder (150) + inst2 partial (350)
        p2 = await client.post(
            f"{BASE}/payments",
            json={
                "enrolment_id": enrolment["id"],
                "amount": "500.00",
                "payment_method": "bank_transfer",
                "reference_number": "NEFT-9001",
                "allocations": [
                    {"installment_id": inst1["id"], "amount": "150.00"},
                    {"installment_id": inst2["id"], "amount": "350.00"},
                ],
            },
            headers=_headers(acc_tok),
        )
        assert p2.status_code == 201
        p2_data = p2.json()

        # Refund 100 from p2 on inst2 -> accountant blocked (403), admin allowed
        adj_body = {
            "adjustment_type": "refund",
            "amount": "100.00",
            "reason": "Fee adjustment after batch transfer approval",
            "allocations": [{"installment_id": inst2["id"], "amount": "100.00"}],
        }
        assert (
            await client.post(
                f"{BASE}/payments/{p2_data['id']}/adjustments",
                json=adj_body,
                headers=_headers(acc_tok),
            )
        ).status_code == 403

        # Over-refund blocked (> 500)
        assert (
            await client.post(
                f"{BASE}/payments/{p2_data['id']}/adjustments",
                json={
                    "adjustment_type": "refund",
                    "amount": "600.00",
                    "reason": "Too large refund",
                    "allocations": [{"installment_id": inst2["id"], "amount": "600.00"}],
                },
                headers=_headers(adm_tok),
            )
        ).status_code == 409

        adj_ok = await client.post(
            f"{BASE}/payments/{p2_data['id']}/adjustments",
            json=adj_body,
            headers=_headers(adm_tok),
        )
        assert adj_ok.status_code == 201
        assert re.fullmatch(
            r"ADJ-CRAC-\d{4}-000001",
            adj_ok.json()["adjustments"][0]["adjustment_number"],
        )

        # Reconcile fee plan, installments, and reports
        plan_after = (
            await client.get(f"{BASE}/fees/plans/{plan['id']}", headers=_headers(adm_tok))
        ).json()
        assert Decimal(plan_after["total_paid"]) == Decimal("750.00")
        assert Decimal(plan_after["total_adjusted"]) == Decimal("100.00")
        assert Decimal(plan_after["net_collected"]) == Decimal("650.00")
        assert Decimal(plan_after["outstanding_balance"]) == Decimal("350.00")

        inst_net_sum = sum(Decimal(i["net_paid_amount"]) for i in plan_after["installments"])
        inst_rem_sum = sum(Decimal(i["remaining_amount"]) for i in plan_after["installments"])
        assert inst_net_sum == Decimal("650.00")
        assert inst_rem_sum == Decimal("350.00")

        today = datetime.now(UTC).date().isoformat()
        report = (
            await client.get(
                f"{BASE}/finance/reports/summary",
                params={"date_from": today, "date_to": today},
                headers=_headers(adm_tok),
            )
        ).json()
        assert Decimal(report["gross_collections"]) == Decimal("750.00")
        assert Decimal(report["total_adjustments"]) == Decimal("100.00")
        assert Decimal(report["net_collections"]) == Decimal("650.00")
        assert Decimal(report["total_outstanding_all_plans"]) == Decimal("350.00")

        dashboard = await client.get(
            f"{BASE}/dashboard/analytics",
            params={"period": "this_month"},
            headers=_headers(adm_tok),
        )
        assert dashboard.status_code == 200
        collection_card = next(
            card
            for card in dashboard.json()["kpis"]
            if card["key"] == "total_collections"
        )
        assert collection_card["value"] == "₹650"
        assert collection_card["gross_value"] == "₹750"

        # SQLAlchemy immutability guard prevents updating/deleting posted Payment
        with sessions() as db:
            row = db.get(Payment, UUID(p1_data["id"]))
            assert row is not None
            row.amount = Decimal("1.00")
            with pytest.raises(ValueError, match="immutable"):
                db.commit()
            db.rollback()

            row = db.get(Payment, UUID(p1_data["id"]))
            db.delete(row)
            with pytest.raises(ValueError, match="immutable"):
                db.commit()
            db.rollback()


@pytest.mark.anyio
async def test_financial_rbac_teacher_blocked_and_student_isolation(
    auth_context, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "storage_root", tmp_path)
    app, sessions = auth_context
    admin = _seed_user(sessions, Role.ADMIN)
    teacher = _seed_user(sessions, Role.TEACHER, "teacher@finance.example.org")
    stu1_user = _seed_user(sessions, Role.STUDENT, "s1@finance.example.org")
    stu2_user = _seed_user(sessions, Role.STUDENT, "s2@finance.example.org")

    async with _client(app) as client:
        adm_tok = await _login(client, admin)
        t_tok = await _login(client, teacher)
        s1_tok = await _login(client, stu1_user)
        s2_tok = await _login(client, stu2_user)

        s1, e1 = await _setup_enrolment(
            client, adm_tok, adm="FIN-S1", student_user_id=str(stu1_user.id), course_code="C-1", batch_code="B-1"
        )
        s2, _ = await _setup_enrolment(
            client, adm_tok, adm="FIN-S2", student_user_id=str(stu2_user.id), course_code="C-2", batch_code="B-2"
        )

        plan1 = (
            await client.post(
                f"{BASE}/fees/plans",
                json={"enrolment_id": e1["id"], "course_fee": "500.00", "plan_type": "full"},
                headers=_headers(adm_tok),
            )
        ).json()
        pay1 = (
            await client.post(
                f"{BASE}/payments",
                json={
                    "enrolment_id": e1["id"],
                    "amount": "500.00",
                    "payment_method": "cash",
                    "allocations": [
                        {"installment_id": plan1["installments"][0]["id"], "amount": "500.00"}
                    ],
                },
                headers=_headers(adm_tok),
            )
        ).json()
        receipt1_id = pay1["receipt"]["id"]

        # Teacher has ZERO access to financial endpoints
        assert (await client.get(f"{BASE}/fees/plans", headers=_headers(t_tok))).status_code == 403
        assert (await client.get(f"{BASE}/payments", headers=_headers(t_tok))).status_code == 403
        assert (
            await client.get(f"{BASE}/finance/reports/summary", headers=_headers(t_tok))
        ).status_code == 403

        # Student 1 can view own summary & download own receipt
        assert (await client.get(f"{BASE}/fees/my-summary", headers=_headers(s1_tok))).status_code == 200
        assert (
            await client.get(
                f"{BASE}/receipts/{receipt1_id}/download", headers=_headers(s1_tok)
            )
        ).status_code == 200

        # Student 2 CANNOT access Student 1's plan, summary, payment, or receipt PDF
        assert (
            await client.get(f"{BASE}/fees/plans/{plan1['id']}", headers=_headers(s2_tok))
        ).status_code == 403
        assert (
            await client.get(
                f"{BASE}/fees/students/{s1['id']}/summary", headers=_headers(s2_tok)
            )
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/payments/{pay1['id']}", headers=_headers(s2_tok))
        ).status_code == 403
        assert (
            await client.get(
                f"{BASE}/receipts/{receipt1_id}/download", headers=_headers(s2_tok)
            )
        ).status_code == 403
        assert (
            await client.get(f"{BASE}/finance/reports/summary", headers=_headers(s1_tok))
        ).status_code == 403
        assert s2["admission_number"] == "FIN-S2"
