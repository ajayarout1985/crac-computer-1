"""Read repositories for student and enrolment records stored in D1."""

from __future__ import annotations

from typing import Any

from app.repositories.d1.session import D1Database, database_id


class D1AcademicsRepository:
    def __init__(self, db: D1Database) -> None:
        self._db = db

    async def student_by_id(self, student_id: object) -> Any:
        return await self._db.first(
            "SELECT * FROM student_profiles WHERE id = ?",
            (database_id(student_id),),
        )

    async def student_for_user(self, user_id: object) -> Any:
        return await self._db.first(
            "SELECT * FROM student_profiles WHERE user_id = ?",
            (database_id(user_id),),
        )

    async def enrolments_for_student(
        self, student_id: object, *, limit: int = 50, offset: int = 0
    ) -> list[Any]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Invalid enrolment pagination.")
        return await self._db.all(
            """
            SELECT bs.*, b.code AS batch_code, b.name AS batch_name,
                   c.id AS course_id, c.title AS course_title
            FROM batch_students bs
            JOIN batches b ON b.id = bs.batch_id
            JOIN courses c ON c.id = b.course_id
            WHERE bs.student_id = ?
            ORDER BY bs.enrolment_date DESC, bs.id
            LIMIT ? OFFSET ?
            """,
            (database_id(student_id), limit, offset),
        )

    async def batches_for_teacher(
        self, teacher_id: object, *, limit: int = 50, offset: int = 0
    ) -> list[Any]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Invalid batch pagination.")
        return await self._db.all(
            """
            SELECT b.*, c.title AS course_title
            FROM batches b
            JOIN courses c ON c.id = b.course_id
            WHERE b.teacher_id = ?
            ORDER BY b.start_date DESC, b.id
            LIMIT ? OFFSET ?
            """,
            (database_id(teacher_id), limit, offset),
        )
