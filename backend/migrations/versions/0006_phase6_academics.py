"""Complete Phase 6 schema: staff profiles, archival fields, and constraints.

Revision ID: 0006_phase6_academics
Revises: ff9f18645296
Create Date: 2026-12-23 19:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_phase6_academics"
down_revision: str | Sequence[str] | None = "ff9f18645296"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema with staff profiles, archival columns, and integrity rules."""
    with op.batch_alter_table("student_profiles") as batch_op:
        batch_op.drop_index("ix_student_profiles_user_id")
        batch_op.create_index(
            "ix_student_profiles_user_id", ["user_id"], unique=True
        )
        batch_op.add_column(
            sa.Column(
                "is_archived",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            )
        )
        batch_op.add_column(
            sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("archived_reason", sa.String(length=240), nullable=True)
        )
        batch_op.create_index("ix_student_profiles_full_name", ["full_name"])
        batch_op.create_index("ix_student_profiles_phone", ["phone"])
        batch_op.create_index(
            "ix_student_profiles_status_archived", ["status", "is_archived"]
        )

    with op.batch_alter_table("teacher_profiles") as batch_op:
        batch_op.add_column(
            sa.Column("employee_code", sa.String(length=32), nullable=True)
        )
        batch_op.add_column(
            sa.Column("alternate_phone", sa.String(length=32), nullable=True)
        )
        batch_op.add_column(
            sa.Column("specialization", sa.String(length=200), nullable=True)
        )
        batch_op.add_column(sa.Column("notes", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "is_archived",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            )
        )
        batch_op.add_column(
            sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_index(
            "ix_teacher_profiles_employee_code", ["employee_code"], unique=True
        )
        batch_op.create_index("ix_teacher_profiles_full_name", ["full_name"])
        batch_op.create_index(
            "ix_teacher_profiles_status_archived",
            ["employment_status", "is_archived"],
        )

    op.create_table(
        "staff_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("employee_code", sa.String(length=32), nullable=True),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("designation", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=120), nullable=True),
        sa.Column("joining_date", sa.Date(), nullable=False),
        sa.Column(
            "employment_status",
            sa.String(length=20),
            server_default="active",
            nullable=False,
        ),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "is_archived",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
            "employment_status IN ('active', 'inactive', 'resigned')",
            name="ck_staff_profiles_employment_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_staff_profiles_user_id", "staff_profiles", ["user_id"], unique=True)
    op.create_index(
        "ix_staff_profiles_employee_code",
        "staff_profiles",
        ["employee_code"],
        unique=True,
    )
    op.create_index("ix_staff_profiles_full_name", "staff_profiles", ["full_name"])
    op.create_index(
        "ix_staff_profiles_status_archived",
        "staff_profiles",
        ["employment_status", "is_archived"],
    )

    with op.batch_alter_table("batches") as batch_op:
        batch_op.drop_constraint("ck_batches_status", type_="check")
        batch_op.create_check_constraint(
            "ck_batches_status",
            "status IN ('planned', 'active', 'completed', 'discontinued', 'suspended', 'archived')",
        )
        batch_op.create_check_constraint(
            "ck_batches_capacity_positive", "capacity > 0"
        )
        batch_op.create_check_constraint(
            "ck_batches_date_order", "end_date >= start_date"
        )
        batch_op.create_index("ix_batches_teacher_id", ["teacher_id"])
        batch_op.create_index("ix_batches_status", ["status"])

    with op.batch_alter_table("batch_students") as batch_op:
        batch_op.add_column(
            sa.Column(
                "capacity_override",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            )
        )
        batch_op.add_column(
            sa.Column("capacity_override_reason", sa.String(length=240), nullable=True)
        )
        batch_op.add_column(
            sa.Column("enrolled_by_id", sa.Uuid(), nullable=True)
        )
        batch_op.add_column(sa.Column("notes", sa.Text(), nullable=True))
        batch_op.create_check_constraint(
            "ck_batch_students_status",
            "status IN ('active', 'completed', 'withdrawn', 'suspended')",
        )
        batch_op.create_check_constraint(
            "ck_batch_students_agreed_fee_nonneg", "agreed_fee >= 0"
        )
        batch_op.create_check_constraint(
            "ck_batch_students_discount_valid",
            "discount_amount >= 0 AND discount_amount <= agreed_fee",
        )
        batch_op.create_foreign_key(
            "fk_batch_students_enrolled_by_id_users",
            "users",
            ["enrolled_by_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_batch_students_status", ["status"])


def downgrade() -> None:
    """Downgrade Phase 6 schema changes."""
    with op.batch_alter_table("batch_students") as batch_op:
        batch_op.drop_index("ix_batch_students_status")
        batch_op.drop_constraint(
            "fk_batch_students_enrolled_by_id_users", type_="foreignkey"
        )
        batch_op.drop_constraint("ck_batch_students_discount_valid", type_="check")
        batch_op.drop_constraint("ck_batch_students_agreed_fee_nonneg", type_="check")
        batch_op.drop_constraint("ck_batch_students_status", type_="check")
        batch_op.drop_column("notes")
        batch_op.drop_column("enrolled_by_id")
        batch_op.drop_column("capacity_override_reason")
        batch_op.drop_column("capacity_override")

    with op.batch_alter_table("batches") as batch_op:
        batch_op.drop_index("ix_batches_status")
        batch_op.drop_index("ix_batches_teacher_id")
        batch_op.drop_constraint("ck_batches_date_order", type_="check")
        batch_op.drop_constraint("ck_batches_capacity_positive", type_="check")
        batch_op.drop_constraint("ck_batches_status", type_="check")
        batch_op.create_check_constraint(
            "ck_batches_status",
            "status IN ('active', 'completed', 'discontinued', 'suspended')",
        )

    op.drop_index("ix_staff_profiles_status_archived", table_name="staff_profiles")
    op.drop_index("ix_staff_profiles_full_name", table_name="staff_profiles")
    op.drop_index("ix_staff_profiles_employee_code", table_name="staff_profiles")
    op.drop_index("ix_staff_profiles_user_id", table_name="staff_profiles")
    op.drop_table("staff_profiles")

    with op.batch_alter_table("teacher_profiles") as batch_op:
        batch_op.drop_index("ix_teacher_profiles_status_archived")
        batch_op.drop_index("ix_teacher_profiles_full_name")
        batch_op.drop_index("ix_teacher_profiles_employee_code")
        batch_op.drop_column("archived_at")
        batch_op.drop_column("is_archived")
        batch_op.drop_column("notes")
        batch_op.drop_column("specialization")
        batch_op.drop_column("alternate_phone")
        batch_op.drop_column("employee_code")

    with op.batch_alter_table("student_profiles") as batch_op:
        batch_op.drop_index("ix_student_profiles_status_archived")
        batch_op.drop_index("ix_student_profiles_phone")
        batch_op.drop_index("ix_student_profiles_full_name")
        batch_op.drop_column("archived_reason")
        batch_op.drop_column("archived_at")
        batch_op.drop_column("is_archived")
        batch_op.drop_index("ix_student_profiles_user_id")
        batch_op.create_index(
            "ix_student_profiles_user_id", ["user_id"], unique=False
        )
