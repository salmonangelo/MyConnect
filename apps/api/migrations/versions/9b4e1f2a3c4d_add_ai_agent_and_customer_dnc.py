"""Add AI lead-calling agent tables and customer Do-Not-Call columns

Revision ID: 9b4e1f2a3c4d
Revises: 8a91c2d3e4f5
Create Date: 2026-12-11 07:40:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

from app.core.permissions import PERMISSIONS_CATALOG, ROLE_PERMISSION_MAP
from app.models.base import new_uuid

revision = "9b4e1f2a3c4d"
down_revision = "8a91c2d3e4f5"
branch_labels = None
depends_on = None


def _sync_ai_permissions(conn: sa.Connection) -> None:
    """Sync any new AI/DNC permissions into already-seeded RBAC tables."""
    roles_table = sa.table(
        "roles",
        sa.column("id", sa.CHAR(36)),
        sa.column("name", sa.String(40)),
    )
    perms_table = sa.table(
        "permissions",
        sa.column("id", sa.CHAR(36)),
        sa.column("key", sa.String(80)),
        sa.column("description", sa.String(255)),
    )
    rp_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.CHAR(36)),
        sa.column("permission_id", sa.CHAR(36)),
    )

    role_rows = conn.execute(sa.select(roles_table.c.id, roles_table.c.name)).fetchall()
    if not role_rows:
        return

    existing_perms = {
        row[1]: row[0]
        for row in conn.execute(sa.select(perms_table.c.id, perms_table.c.key)).fetchall()
    }
    for key, desc in PERMISSIONS_CATALOG.items():
        if key not in existing_perms:
            pid = new_uuid()
            conn.execute(perms_table.insert().values(id=pid, key=key, description=desc))
            existing_perms[key] = pid

    role_id_by_name = {row[1]: row[0] for row in role_rows}
    existing_pairs = {
        (row[0], row[1])
        for row in conn.execute(sa.select(rp_table.c.role_id, rp_table.c.permission_id)).fetchall()
    }
    for role_name, perm_keys in ROLE_PERMISSION_MAP.items():
        role_id = role_id_by_name.get(role_name)
        if not role_id:
            continue
        for key in perm_keys:
            perm_id = existing_perms.get(key)
            if perm_id and (role_id, perm_id) not in existing_pairs:
                conn.execute(rp_table.insert().values(role_id=role_id, permission_id=perm_id))
                existing_pairs.add((role_id, perm_id))


def upgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name
    ts_default = (
        sa.text("CURRENT_TIMESTAMP(6)")
        if dialect_name == "mysql"
        else sa.text("CURRENT_TIMESTAMP")
    )
    dt_type = sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql")

    with op.batch_alter_table("customers") as batch_op:
        batch_op.add_column(
            sa.Column("do_not_call", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("dnc_reason", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("dnc_marked_at", dt_type, nullable=True))
        batch_op.add_column(sa.Column("dnc_marked_by_user_id", sa.CHAR(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_customers_dnc_marked_by_user",
            "users",
            ["dnc_marked_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "ai_agent_configs",
        sa.Column("organization_id", sa.CHAR(length=36), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("kill_switch_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("text_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("browser_voice_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("exotel_voice_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("default_language", sa.String(length=16), nullable=False, server_default="en-IN"),
        sa.Column("tts_speaker", sa.String(length=40), nullable=False, server_default="anushka"),
        sa.Column("respect_business_hours", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("max_attempts_per_lead", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("cooldown_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("system_prompt_override", sa.Text(), nullable=True),
        sa.Column("sarvam_api_key_encrypted", sa.Text(), nullable=True),
        sa.Column("updated_by_user_id", sa.CHAR(length=36), nullable=True),
        sa.Column("id", sa.CHAR(length=36), nullable=False),
        sa.Column("created_at", dt_type, server_default=ts_default, nullable=False),
        sa.Column("updated_at", dt_type, server_default=ts_default, nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", name="uq_ai_agent_configs_org"),
    )

    op.create_table(
        "ai_call_sessions",
        sa.Column("organization_id", sa.CHAR(length=36), nullable=False),
        sa.Column("branch_id", sa.CHAR(length=36), nullable=False),
        sa.Column("team_id", sa.CHAR(length=36), nullable=True),
        sa.Column("lead_id", sa.CHAR(length=36), nullable=False),
        sa.Column("customer_id", sa.CHAR(length=36), nullable=False),
        sa.Column("assigned_user_id", sa.CHAR(length=36), nullable=True),
        sa.Column("call_id", sa.CHAR(length=36), nullable=True),
        sa.Column("channel", sa.String(length=24), nullable=False, server_default="text"),
        sa.Column("direction", sa.String(length=16), nullable=False, server_default="outbound"),
        sa.Column("provider", sa.String(length=24), nullable=False, server_default="mock"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="en-IN"),
        sa.Column("turn_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("extracted_intent_json", sa.JSON(), nullable=True),
        sa.Column("recommended_disposition", sa.String(length=40), nullable=True),
        sa.Column("takeover_reason", sa.String(length=255), nullable=True),
        sa.Column("taken_over_by_user_id", sa.CHAR(length=36), nullable=True),
        sa.Column("started_at", dt_type, nullable=True),
        sa.Column("ended_at", dt_type, nullable=True),
        sa.Column("id", sa.CHAR(length=36), nullable=False),
        sa.Column("created_at", dt_type, server_default=ts_default, nullable=False),
        sa.Column("updated_at", dt_type, server_default=ts_default, nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["lead_id"], ["leads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["call_id"], ["calls.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["taken_over_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_sessions_org_branch_status",
        "ai_call_sessions",
        ["organization_id", "branch_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_ai_sessions_org_lead_created",
        "ai_call_sessions",
        ["organization_id", "lead_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_ai_sessions_assigned_status",
        "ai_call_sessions",
        ["assigned_user_id", "status"],
        unique=False,
    )

    op.create_table(
        "ai_messages",
        sa.Column("organization_id", sa.CHAR(length=36), nullable=False),
        sa.Column("session_id", sa.CHAR(length=36), nullable=False),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("audio_object_key", sa.String(length=512), nullable=True),
        sa.Column("stt_latency_ms", sa.Integer(), nullable=True),
        sa.Column("llm_latency_ms", sa.Integer(), nullable=True),
        sa.Column("tts_latency_ms", sa.Integer(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("id", sa.CHAR(length=36), nullable=False),
        sa.Column("created_at", dt_type, server_default=ts_default, nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["session_id"], ["ai_call_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ai_messages_session_created", "ai_messages", ["session_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_ai_messages_org_session", "ai_messages", ["organization_id", "session_id"], unique=False
    )

    _sync_ai_permissions(bind)


def downgrade() -> None:
    op.drop_index("ix_ai_messages_org_session", table_name="ai_messages")
    op.drop_index("ix_ai_messages_session_created", table_name="ai_messages")
    op.drop_table("ai_messages")

    op.drop_index("ix_ai_sessions_assigned_status", table_name="ai_call_sessions")
    op.drop_index("ix_ai_sessions_org_lead_created", table_name="ai_call_sessions")
    op.drop_index("ix_ai_sessions_org_branch_status", table_name="ai_call_sessions")
    op.drop_table("ai_call_sessions")

    op.drop_table("ai_agent_configs")

    with op.batch_alter_table("customers") as batch_op:
        batch_op.drop_constraint("fk_customers_dnc_marked_by_user", type_="foreignkey")
        batch_op.drop_column("dnc_marked_by_user_id")
        batch_op.drop_column("dnc_marked_at")
        batch_op.drop_column("dnc_reason")
        batch_op.drop_column("do_not_call")
