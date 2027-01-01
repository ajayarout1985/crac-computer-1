"""Add Phase 8 attendance sessions/records and assessments/results tables.

Revision ID: 0008_phase8_attendance
Revises: 0007_phase7_fees_payments
Create Date: 2026-12-29 19:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_phase8_attendance"
down_revision: str | Sequence[str] | None = "0007_phase7_fees_payments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "attendance_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("taken_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["taken_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "batch_id", "session_date", name="uq_attendance_sessions_batch_date"
        ),
    )
    op.create_index(
        "ix_attendance_sessions_batch_id", "attendance_sessions", ["batch_id"]
    )
    op.create_index(
        "ix_attendance_sessions_session_date", "attendance_sessions", ["session_date"]
    )

    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("remarks", sa.String(length=240), nullable=True),
        sa.Column("marked_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('present', 'absent', 'late', 'excused')",
            name="ck_attendance_records_status",
        ),
        sa.ForeignKeyConstraint(["marked_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["attendance_sessions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["student_profiles.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "session_id", "student_id", name="uq_attendance_records_session_student"
        ),
    )
    op.create_index(
        "ix_attendance_records_session_id", "attendance_records", ["session_id"]
    )
    op.create_index(
        "ix_attendance_records_student_id", "attendance_records", ["student_id"]
    )

    op.create_table(
        "assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column(
            "assessment_type",
            sa.String(length=20),
            server_default="exam",
            nullable=False,
        ),
        sa.Column("max_marks", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column(
            "pass_marks",
            sa.Numeric(precision=6, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("assessment_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_released",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "assessment_type IN ('quiz', 'assignment', 'practical', 'exam', 'project', 'other')",
            name="ck_assessments_type",
        ),
        sa.CheckConstraint("max_marks > 0", name="ck_assessments_max_marks_pos"),
        sa.CheckConstraint(
            "pass_marks >= 0 AND pass_marks <= max_marks",
            name="ck_assessments_pass_marks_valid",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_assessments_batch_id", "assessments", ["batch_id"])
    op.create_index("ix_assessments_date", "assessments", ["assessment_date"])

    op.create_table(
        "assessment_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status", sa.String(length=16), server_default="graded", nullable=False
        ),
        sa.Column("marks_obtained", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("grade", sa.String(length=16), nullable=True),
        sa.Column("remarks", sa.String(length=240), nullable=True),
        sa.Column("graded_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('graded', 'absent', 'excused')",
            name="ck_assessment_results_status",
        ),
        sa.CheckConstraint(
            "marks_obtained IS NULL OR marks_obtained >= 0",
            name="ck_assessment_results_marks_nonneg",
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"], ["assessments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["graded_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["student_id"], ["student_profiles.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "assessment_id",
            "student_id",
            name="uq_assessment_results_assessment_student",
        ),
    )
    op.create_index(
        "ix_assessment_results_assessment_id", "assessment_results", ["assessment_id"]
    )
    op.create_index(
        "ix_assessment_results_student_id", "assessment_results", ["student_id"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_assessment_results_student_id", table_name="assessment_results"
    )
    op.drop_index(
        "ix_assessment_results_assessment_id", table_name="assessment_results"
    )
    op.drop_table("assessment_results")
    op.drop_index("ix_assessments_date", table_name="assessments")
    op.drop_index("ix_assessments_batch_id", table_name="assessments")
    op.drop_table("assessments")
    op.drop_index(
        "ix_attendance_records_student_id", table_name="attendance_records"
    )
    op.drop_index(
        "ix_attendance_records_session_id", table_name="attendance_records"
    )
    op.drop_table("attendance_records")
    op.drop_index(
        "ix_attendance_sessions_session_date", table_name="attendance_sessions"
    )
    op.drop_index(
        "ix_attendance_sessions_batch_id", table_name="attendance_sessions"
    )
    op.drop_table("attendance_sessions")
