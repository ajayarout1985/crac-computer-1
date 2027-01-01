"""Add Phase 9 certificate templates and issuance/revocation/reissue metadata.

Revision ID: 0009_phase9_certificates
Revises: 0008_phase8_attendance
Create Date: 2026-12-29 20:02:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_phase9_certificates"
down_revision: str | Sequence[str] | None = "0008_phase8_attendance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "certificate_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "title_text",
            sa.String(length=160),
            server_default="CERTIFICATE OF COMPLETION",
            nullable=False,
        ),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("signatory_name", sa.String(length=120), nullable=True),
        sa.Column("signatory_designation", sa.String(length=120), nullable=True),
        sa.Column("footer_text", sa.String(length=240), nullable=True),
        sa.Column(
            "is_default",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    with op.batch_alter_table("certificates") as batch_op:
        batch_op.add_column(sa.Column("student_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("course_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("enrolment_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("template_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("grade", sa.String(length=32), nullable=True))
        batch_op.add_column(
            sa.Column("pdf_storage_path", sa.String(length=512), nullable=True)
        )
        batch_op.add_column(
            sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("issued_by_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("revoked_by_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("revoke_reason", sa.String(length=500), nullable=True)
        )
        batch_op.add_column(sa.Column("reissued_from_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_certificates_student_id_student_profiles",
            "student_profiles",
            ["student_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_foreign_key(
            "fk_certificates_course_id_courses",
            "courses",
            ["course_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_certificates_enrolment_id_batch_students",
            "batch_students",
            ["enrolment_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_certificates_template_id_certificate_templates",
            "certificate_templates",
            ["template_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_certificates_issued_by_id_users",
            "users",
            ["issued_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_certificates_revoked_by_id_users",
            "users",
            ["revoked_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_certificates_reissued_from_id_certificates",
            "certificates",
            ["reissued_from_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_certificates_student_id", ["student_id"])
        batch_op.create_index("ix_certificates_status", ["status"])


def downgrade() -> None:
    with op.batch_alter_table("certificates") as batch_op:
        batch_op.drop_index("ix_certificates_status")
        batch_op.drop_index("ix_certificates_student_id")
        batch_op.drop_constraint(
            "fk_certificates_reissued_from_id_certificates", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_certificates_revoked_by_id_users", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_certificates_issued_by_id_users", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_certificates_template_id_certificate_templates", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_certificates_enrolment_id_batch_students", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_certificates_course_id_courses", type_="foreignkey"
        )
        batch_op.drop_constraint(
            "fk_certificates_student_id_student_profiles", type_="foreignkey"
        )
        batch_op.drop_column("updated_at")
        batch_op.drop_column("reissued_from_id")
        batch_op.drop_column("revoke_reason")
        batch_op.drop_column("revoked_by_id")
        batch_op.drop_column("revoked_at")
        batch_op.drop_column("issued_by_id")
        batch_op.drop_column("issued_at")
        batch_op.drop_column("pdf_storage_path")
        batch_op.drop_column("grade")
        batch_op.drop_column("template_id")
        batch_op.drop_column("enrolment_id")
        batch_op.drop_column("course_id")
        batch_op.drop_column("student_id")

    op.drop_table("certificate_templates")
