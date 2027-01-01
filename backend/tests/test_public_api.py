import hashlib
from datetime import date
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.models.public import Certificate, Course, CourseModule, Enquiry


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    )


def _course(*, slug: str, published: bool = True, status: str = "active") -> Course:
    return Course(
        code=f"CODE-{slug}",
        slug=slug,
        title=f"Course {slug}",
        category="Demo",
        short_description="Synthetic course summary",
        description="Synthetic course description.",
        duration="12 weeks",
        eligibility="Open to beginners",
        learning_outcomes=["Build practical skills"],
        mode="classroom",
        fee_amount=Decimal("1250.00"),
        internship_available=False,
        is_published=published,
        status=status,
    )


@pytest.mark.anyio
async def test_public_institute_and_catalogue_use_configured_and_published_data(
    auth_context: tuple[FastAPI, sessionmaker],
) -> None:
    app, sessions = auth_context
    with sessions() as db:
        published = _course(slug="published")
        published.modules.append(
            CourseModule(title="First module", description="Basics", sort_order=1)
        )
        db.add_all(
            [
                published,
                _course(slug="hidden", published=False),
                _course(slug="archived", status="archived"),
            ]
        )
        db.commit()
        published_id = published.id

    async with _client(app) as client:
        institute_response = await client.get("/api/v1/public/institute")
        catalogue_response = await client.get("/api/v1/public/courses")
        detail_response = await client.get("/api/v1/public/courses/published")
        hidden_response = await client.get("/api/v1/public/courses/hidden")

    assert institute_response.status_code == 200
    assert institute_response.json() == {
        "name": "CRAC COMPUTER",
        "address": "Agarapada, Bhadrak – 756115, Odisha, India",
        "phone": None,
        "email": None,
        "website": None,
    }
    assert catalogue_response.status_code == 200
    assert [course["slug"] for course in catalogue_response.json()] == ["published"]
    assert detail_response.status_code == 200
    assert detail_response.json()["id"] == str(published_id)
    assert detail_response.json()["modules"] == [
        {"title": "First module", "description": "Basics", "sort_order": 1}
    ]
    assert hidden_response.status_code == 404


@pytest.mark.anyio
async def test_enquiry_requires_consent_and_published_course_and_returns_reference_only(
    auth_context: tuple[FastAPI, sessionmaker],
) -> None:
    app, sessions = auth_context
    with sessions() as db:
        published = _course(slug="available")
        hidden = _course(slug="unpublished", published=False)
        db.add_all([published, hidden])
        db.commit()
        published_id = published.id
        hidden_id = hidden.id

    valid_body = {
        "full_name": "Synthetic Visitor",
        "phone": "+91 98765 43210",
        "email": "  PERSON@EXAMPLE.ORG ",
        "interested_course_id": str(published_id),
        "preferred_contact_time": " afternoons ",
        "message": "Please share more course information.",
        "privacy_consent": True,
    }
    async with _client(app) as client:
        response = await client.post("/api/v1/public/enquiries", json=valid_body)
        denied_course = await client.post(
            "/api/v1/public/enquiries",
            json={**valid_body, "interested_course_id": str(hidden_id)},
        )
        denied_consent = await client.post(
            "/api/v1/public/enquiries",
            json={**valid_body, "privacy_consent": False},
        )

    assert response.status_code == 201
    assert set(response.json()) == {"reference_id"}
    assert denied_course.status_code == 422
    assert denied_consent.status_code == 422
    with sessions() as db:
        enquiry = db.query(Enquiry).one()
        assert enquiry.email == "person@example.org"
        assert enquiry.phone == "+91 98765 43210"
        assert enquiry.interested_course_id == published_id
        assert enquiry.preferred_contact_time == "afternoons"
        assert enquiry.privacy_consent_version == "enquiry-v1"
        assert enquiry.privacy_consent_at is not None


@pytest.mark.anyio
async def test_enquiry_rate_limit_returns_retry_after(
    auth_context: tuple[FastAPI, sessionmaker],
) -> None:
    app, _ = auth_context
    body = {
        "full_name": "Synthetic Visitor",
        "phone": "9876543210",
        "message": "Please contact me with more information.",
        "privacy_consent": True,
    }
    async with _client(app) as client:
        responses = [
            await client.post("/api/v1/public/enquiries", json=body)
            for _ in range(6)
        ]

    assert [response.status_code for response in responses] == [
        201,
        201,
        201,
        201,
        201,
        429,
    ]
    assert responses[-1].headers["retry-after"] == "3600"


@pytest.mark.anyio
async def test_certificate_verification_discloses_only_issued_minimal_details(
    auth_context: tuple[FastAPI, sessionmaker],
) -> None:
    app, sessions = auth_context
    valid_token = "a" * 48
    revoked_token = "b" * 48
    with sessions() as db:
        db.add_all(
            [
                Certificate(
                    certificate_number="DEMO-001",
                    verification_token_hash=hashlib.sha256(
                        valid_token.encode()
                    ).hexdigest(),
                    student_name="Synthetic Student",
                    course_name="Synthetic Course",
                    issue_date=date(2025, 1, 15),
                    status="issued",
                ),
                Certificate(
                    certificate_number="DEMO-002",
                    verification_token_hash=hashlib.sha256(
                        revoked_token.encode()
                    ).hexdigest(),
                    student_name="Another Synthetic Student",
                    course_name="Another Synthetic Course",
                    issue_date=date(2025, 2, 15),
                    status="revoked",
                ),
            ]
        )
        db.commit()

    async with _client(app) as client:
        valid = await client.post(
            "/api/v1/public/certificate-verification",
            json={"verification_token": valid_token},
        )
        invalid = await client.post(
            "/api/v1/public/certificate-verification",
            json={"verification_token": "c" * 48},
        )
        revoked = await client.post(
            "/api/v1/public/certificate-verification",
            json={"verification_token": revoked_token},
        )

    assert valid.status_code == 200
    assert valid.headers["cache-control"] == "no-store"
    assert valid.json() == {
        "valid": True,
        "certificate_number": "DEMO-001",
        "student_name": "Synthetic Student",
        "course_name": "Synthetic Course",
        "issue_date": "2025-01-15",
    }
    assert invalid.json() == {
        "valid": False,
        "certificate_number": None,
        "student_name": None,
        "course_name": None,
        "issue_date": None,
    }
    assert revoked.json() == invalid.json()


@pytest.mark.anyio
async def test_certificate_verification_rate_limit(
    auth_context: tuple[FastAPI, sessionmaker],
) -> None:
    app, _ = auth_context
    async with _client(app) as client:
        responses = [
            await client.post(
                "/api/v1/public/certificate-verification",
                json={"verification_token": "d" * 48},
            )
            for _ in range(31)
        ]

    assert all(response.status_code == 200 for response in responses[:30])
    assert responses[-1].status_code == 429
    assert responses[-1].headers["retry-after"] == "60"
