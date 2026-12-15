"""Add AI outbound call and auto-filled disposition fields

Revision ID: c4f8a2b91e07
Revises: 8a91c2d3e4f5
Create Date: 2026-12-15 17:30:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "c4f8a2b91e07"
down_revision = "8a91c2d3e4f5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "calls",
        sa.Column("is_ai_call", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("calls", sa.Column("ai_transcript", sa.Text(), nullable=True))
    op.add_column("calls", sa.Column("ai_extracted_json", sa.JSON(), nullable=True))
    op.add_column("calls", sa.Column("recording_url", sa.String(length=512), nullable=True))

    op.add_column(
        "call_dispositions",
        sa.Column("is_ai_auto_filled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "call_dispositions",
        sa.Column("followup_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("call_dispositions", "followup_at")
    op.drop_column("call_dispositions", "is_ai_auto_filled")

    op.drop_column("calls", "recording_url")
    op.drop_column("calls", "ai_extracted_json")
    op.drop_column("calls", "ai_transcript")
    op.drop_column("calls", "is_ai_call")
