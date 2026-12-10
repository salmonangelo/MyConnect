"""Add lead intake, geo routing, load control, and CSAT columns

Revision ID: 8a91c2d3e4f5
Revises: 5f050792e65f
Create Date: 2026-12-10 14:00:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "8a91c2d3e4f5"
down_revision = "5f050792e65f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("branches", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("branches", sa.Column("longitude", sa.Float(), nullable=True))
    op.add_column(
        "branches",
        sa.Column("service_radius_km", sa.Integer(), nullable=False, server_default="50"),
    )
    op.add_column(
        "branches",
        sa.Column("is_default_queue", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "branches",
        sa.Column("default_caller_load_cap", sa.Integer(), nullable=False, server_default="25"),
    )

    op.add_column(
        "employee_profiles",
        sa.Column("is_on_leave", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("employee_profiles", sa.Column("max_load_cap", sa.Integer(), nullable=True))

    op.add_column("leads", sa.Column("age", sa.Integer(), nullable=True))
    op.add_column("leads", sa.Column("goal", sa.String(length=160), nullable=True))
    op.add_column("leads", sa.Column("location_input", sa.String(length=160), nullable=True))
    op.add_column("leads", sa.Column("pincode", sa.String(length=12), nullable=True))
    op.add_column("leads", sa.Column("matched_lat", sa.Float(), nullable=True))
    op.add_column("leads", sa.Column("matched_lng", sa.Float(), nullable=True))
    op.add_column(
        "leads",
        sa.Column("assignment_status", sa.String(length=32), nullable=False, server_default="assigned"),
    )
    op.add_column(
        "leads",
        sa.Column("consent_given", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("leads", sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("leads", sa.Column("first_called_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("call_dispositions", sa.Column("satisfaction_score", sa.Integer(), nullable=True))
    op.add_column("call_dispositions", sa.Column("summary", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("call_dispositions", "summary")
    op.drop_column("call_dispositions", "satisfaction_score")

    op.drop_column("leads", "first_called_at")
    op.drop_column("leads", "consent_at")
    op.drop_column("leads", "consent_given")
    op.drop_column("leads", "assignment_status")
    op.drop_column("leads", "matched_lng")
    op.drop_column("leads", "matched_lat")
    op.drop_column("leads", "pincode")
    op.drop_column("leads", "location_input")
    op.drop_column("leads", "goal")
    op.drop_column("leads", "age")

    op.drop_column("employee_profiles", "max_load_cap")
    op.drop_column("employee_profiles", "is_on_leave")

    op.drop_column("branches", "default_caller_load_cap")
    op.drop_column("branches", "is_default_queue")
    op.drop_column("branches", "service_radius_km")
    op.drop_column("branches", "longitude")
    op.drop_column("branches", "latitude")
