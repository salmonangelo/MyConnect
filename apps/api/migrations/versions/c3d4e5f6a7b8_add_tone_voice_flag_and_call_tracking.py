"""Add independent tone_voice_enabled flag and Tone call tracking on AICallSession

Revision ID: c3d4e5f6a7b8
Revises: 9b4e1f2a3c4d
Create Date: 2026-12-11 15:10:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "c3d4e5f6a7b8"
down_revision = "9b4e1f2a3c4d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ai_agent_configs") as batch_op:
        batch_op.add_column(
            sa.Column("tone_voice_enabled", sa.Boolean(), nullable=False, server_default=sa.false())
        )

    with op.batch_alter_table("ai_call_sessions") as batch_op:
        batch_op.add_column(sa.Column("tone_call_id", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("tone_number_id", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("tone_idempotency_key", sa.String(length=64), nullable=True))
        batch_op.create_index(
            "ix_ai_sessions_org_tone_call_id",
            ["organization_id", "tone_call_id"],
            unique=False,
        )
        batch_op.create_unique_constraint(
            "uq_ai_sessions_org_tone_idem",
            ["organization_id", "tone_idempotency_key"],
        )


def downgrade() -> None:
    with op.batch_alter_table("ai_call_sessions") as batch_op:
        batch_op.drop_constraint("uq_ai_sessions_org_tone_idem", type_="unique")
        batch_op.drop_index("ix_ai_sessions_org_tone_call_id")
        batch_op.drop_column("tone_idempotency_key")
        batch_op.drop_column("tone_number_id")
        batch_op.drop_column("tone_call_id")

    with op.batch_alter_table("ai_agent_configs") as batch_op:
        batch_op.drop_column("tone_voice_enabled")
