"""add composite indexes for leads updated_at and calls created_at

Revision ID: c3d8a1e7b201
Revises: 9b4e1f2a3c4d
Create Date: 2026-12-11 16:40:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "c3d8a1e7b201"
down_revision: Union[str, Sequence[str], None] = "9b4e1f2a3c4d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("ix_leads_org_updated", "leads", ["organization_id", "updated_at"], unique=False)
    op.create_index("ix_calls_org_created", "calls", ["organization_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_calls_org_created", table_name="calls")
    op.drop_index("ix_leads_org_updated", table_name="leads")
