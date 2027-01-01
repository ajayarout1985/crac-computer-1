"""D1 repositories for public institute data and minimal certificate verification."""

from __future__ import annotations

from typing import Any

from app.repositories.d1.session import D1Database, database_id


class D1PublicRepository:
    def __init__(self, db: D1Database) -> None:
        self._db = db

    async def institute_settings(self) -> Any:
        return await self._db.first(
            "SELECT name, address, phone, email, website "
            "FROM institute_settings WHERE id = ?",
            (1,),
        )

    async def published_courses(self, *, limit: int = 50, offset: int = 0) -> list[Any]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Invalid course pagination.")
        return await self._db.all(
            """
            SELECT id, code, slug, title, category, short_description, description,
                   duration, eligibility, learning_outcomes, mode, fee_amount,
                   currency, internship_available
            FROM courses
            WHERE is_published = 1 AND status = 'active'
            ORDER BY title, id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )

    async def course_modules(self, course_id: object) -> list[Any]:
        return await self._db.all(
            """
            SELECT id, title, description, sort_order
            FROM course_modules
            WHERE course_id = ?
            ORDER BY sort_order, id
            """,
            (database_id(course_id),),
        )

    async def add_enquiry(
        self,
        *,
        enquiry_id: object,
        full_name: str,
        phone: str,
        email: str | None,
        interested_course_id: object | None,
        preferred_contact_time: str | None,
        message: str,
        privacy_consent_version: str,
        privacy_consent_at: str,
        created_at: str,
    ) -> None:
        await self._db.run(
            """
            INSERT INTO enquiries (
                id, full_name, phone, email, interested_course_id,
                preferred_contact_time, message, privacy_consent_version,
                privacy_consent_at, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?)
            """,
            (
                database_id(enquiry_id),
                full_name,
                phone,
                email,
                database_id(interested_course_id)
                if interested_course_id is not None
                else None,
                preferred_contact_time,
                message,
                privacy_consent_version,
                privacy_consent_at,
                created_at,
            ),
        )

    async def issued_certificate(self, token_hash: str) -> Any:
        return await self._db.first(
            """
            SELECT certificate_number, student_name, course_name, issue_date
            FROM certificates
            WHERE verification_token_hash = ? AND status = 'issued'
            """,
            (token_hash,),
        )
