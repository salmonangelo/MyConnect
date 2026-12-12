"""merge perf indexes and tone voice tracking

Revision ID: 8d6a0d34d8ad
Revises: c3d8a1e7b201, c3d4e5f6a7b8
Create Date: 2026-12-11 23:54:49.960387
"""

from collections.abc import Sequence

revision: str = "8d6a0d34d8ad"
down_revision: str | tuple[str, str] | None = ("c3d8a1e7b201", "c3d4e5f6a7b8")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
