"""Establish the initial migration baseline.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-20
"""

from typing import Sequence, Union

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the initial schema baseline; domain tables arrive in later phases."""


def downgrade() -> None:
    """Remove this baseline revision."""
