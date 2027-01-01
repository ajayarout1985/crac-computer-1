"""Database-backed generation of institute identifiers."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import InstrumentedAttribute

from app.models.finance import FinancialSequence


def next_code(
    db: Session,
    prefix: str,
    year: int,
    code_column: InstrumentedAttribute[Any] | None = None,
) -> str:
    key = f"{prefix}-CRAC-{year}"
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert = postgresql_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise RuntimeError(f"Code generation is not supported for {dialect}.")

    while True:
        statement = insert(FinancialSequence).values(key=key, last_value=1)
        statement = statement.on_conflict_do_update(
            index_elements=[FinancialSequence.key],
            set_={"last_value": FinancialSequence.last_value + 1},
        ).returning(FinancialSequence.last_value)
        number = db.scalar(statement)
        code = f"{prefix}-CRAC-{year}-{number:06d}"

        if code_column is None or db.scalar(
            select(code_column).where(code_column == code)
        ) is None:
            return code
