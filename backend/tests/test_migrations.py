from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_initial_migration_can_upgrade_and_downgrade() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    engine = create_engine("sqlite:///:memory:")

    with engine.begin() as connection:
        config.attributes["connection"] = connection

        command.upgrade(config, "head")
        table_names = inspect(connection).get_table_names()
        assert {
            "alembic_version",
            "users",
            "refresh_sessions",
            "courses",
            "course_modules",
            "enquiries",
            "certificates",
            "public_rate_limits",
            "student_profiles",
            "teacher_profiles",
            "staff_profiles",
            "batches",
            "batch_students",
            "financial_sequences",
            "fee_plans",
            "installments",
            "payments",
            "payment_allocations",
            "payment_adjustments",
            "payment_adjustment_allocations",
            "receipts",
            "attendance_sessions",
            "attendance_records",
            "assessments",
            "assessment_results",
            "certificate_templates",
        } <= set(table_names)

        command.downgrade(config, "base")
        assert connection.execute(text("SELECT version_num FROM alembic_version")).all() == []
        assert {
            "users",
            "refresh_sessions",
            "courses",
            "course_modules",
            "enquiries",
            "certificates",
            "public_rate_limits",
        }.isdisjoint(
            inspect(connection).get_table_names()
        )

    engine.dispose()
