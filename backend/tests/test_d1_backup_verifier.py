import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

import app.models
from app.core.dependencies import Base
from scripts.verify_d1_backup import EXPECTED_ALEMBIC_REVISION, verify_backup


def test_backup_verifier_reads_matching_schema_and_data_without_writing(
    tmp_path: Path,
) -> None:
    source_path = tmp_path / "source.db"
    backup_path = tmp_path / "backup.db"
    engine = create_engine(f"sqlite:///{source_path}")
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE alembic_version "
                "(version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
            )
        )
        connection.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:revision)"),
            {"revision": EXPECTED_ALEMBIC_REVISION},
        )
    engine.dispose()

    source = sqlite3.connect(source_path)
    source.execute(
        "INSERT INTO users (id, email, password_hash, role) "
        "VALUES ('synthetic-user', 'test@example.invalid', 'synthetic-hash', 'admin')"
    )
    source.commit()
    backup = sqlite3.connect(backup_path)
    try:
        source.backup(backup)
    finally:
        backup.close()
        source.close()

    source_before = source_path.read_bytes()
    backup_before = backup_path.read_bytes()
    counts = verify_backup(source_path, backup_path)

    assert len(counts) == len(Base.metadata.tables)
    assert counts["users"] == 1
    assert all(count == 0 for table, count in counts.items() if table != "users")
    assert source_path.read_bytes() == source_before
    assert backup_path.read_bytes() == backup_before

    backup = sqlite3.connect(backup_path)
    try:
        backup.execute(
            "UPDATE users SET password_hash = 'different-hash' "
            "WHERE id = 'synthetic-user'"
        )
        backup.commit()
    finally:
        backup.close()
    with pytest.raises(ValueError, match="data differ in users"):
        verify_backup(source_path, backup_path)
