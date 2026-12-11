from datetime import datetime

from sqlalchemy import (
    CHAR,
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin, utc_now


class Customer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("organization_id", "phone_e164", name="uq_customers_org_phone"),
        Index("ix_customers_org_name", "organization_id", "full_name"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    alternate_phone_e164: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(190), nullable=True)
    company: Mapped[str | None] = mapped_column(String(160), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    do_not_call: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dnc_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dnc_marked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    dnc_marked_by_user_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    leads: Mapped[list["Lead"]] = relationship(back_populates="customer", lazy="raise")


class Lead(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "leads"
    __table_args__ = (
        Index("ix_leads_org_branch_status", "organization_id", "branch_id", "status"),
        Index("ix_leads_org_assigned_status", "organization_id", "assigned_to_user_id", "status"),
        Index("ix_leads_org_customer", "organization_id", "customer_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    team_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_to_user_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="New")
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    goal: Mapped[str | None] = mapped_column(String(160), nullable=True)
    location_input: Mapped[str | None] = mapped_column(String(160), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(12), nullable=True)
    matched_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    matched_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    assignment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="assigned")
    consent_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    first_called_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_contacted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    converted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    customer: Mapped["Customer"] = relationship(back_populates="leads", lazy="raise")
    activities: Mapped[list["LeadActivity"]] = relationship(back_populates="lead", lazy="raise")


class LeadActivity(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "lead_activities"
    __table_args__ = (
        Index("ix_lead_activities_lead_created", "lead_id", "created_at"),
        Index("ix_lead_activities_customer_created", "customer_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    lead_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    activity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    lead: Mapped["Lead"] = relationship(back_populates="activities", lazy="raise")
