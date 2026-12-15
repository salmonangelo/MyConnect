from datetime import datetime

from sqlalchemy import (
    CHAR,
    JSON,
    Boolean,
    Computed,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin, utc_now


class TelephonyConfig(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-only central telephony settings. No branch_id by invariant."""

    __tablename__ = "telephony_configs"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_telephony_config_org"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    provider_type: Mapped[str] = mapped_column(String(24), nullable=False, default="simulator")
    exotel_region: Mapped[str] = mapped_column(String(8), nullable=False, default="in")
    exotel_account_sid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exotel_api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    exotel_api_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    exotel_subdomain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    webhook_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_token_sha256: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    recording_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    recording_channels: Mapped[str] = mapped_column(String(16), nullable=False, default="dual")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_health_check_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_health_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    numbers: Mapped[list["TelephonyNumber"]] = relationship(
        back_populates="telephony_config", lazy="raise"
    )


class TelephonyNumber(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization virtual numbers with MySQL 8 generated active_slot uniqueness."""

    __tablename__ = "telephony_numbers"
    __table_args__ = (
        UniqueConstraint("organization_id", "active_slot", name="uq_telnum_org_active_slot"),
        UniqueConstraint("active_phone_e164", name="uq_telnum_global_active_phone"),
        Index("ix_telnum_org_dir", "organization_id", "direction", "is_active"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    telephony_config_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("telephony_configs.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # incoming | outgoing
    phone_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    exophone_sid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    active_slot: Mapped[str | None] = mapped_column(
        String(16),
        Computed("CASE WHEN is_active = 1 THEN direction ELSE NULL END", persisted=True),
        nullable=True,
    )
    active_phone_e164: Mapped[str | None] = mapped_column(
        String(20),
        Computed("CASE WHEN is_active = 1 THEN phone_e164 ELSE NULL END", persisted=True),
        nullable=True,
    )

    telephony_config: Mapped["TelephonyConfig"] = relationship(
        back_populates="numbers", lazy="raise"
    )


class Call(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "calls"
    __table_args__ = (
        UniqueConstraint("provider_call_id", name="uq_calls_provider_call_id"),
        Index("ix_calls_org_branch_created", "organization_id", "branch_id", "created_at"),
        Index("ix_calls_emp_status", "employee_user_id", "status"),
        Index("ix_calls_status", "status"),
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
    lead_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    employee_user_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    telephony_number_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("telephony_numbers.id", ondelete="RESTRICT"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # incoming | outgoing
    provider: Mapped[str] = mapped_column(String(24), nullable=False)  # simulator | exotel
    provider_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    from_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    to_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    caller_id_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    disposition_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    disposition_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_required"
    )
    is_ai_call: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ai_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_extracted_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    recording_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    legs: Mapped[list["CallLeg"]] = relationship(back_populates="call", lazy="raise")
    recording: Mapped["CallRecording | None"] = relationship(
        back_populates="call", uselist=False, lazy="raise"
    )
    disposition: Mapped["CallDisposition | None"] = relationship(
        back_populates="call", uselist=False, lazy="raise"
    )


class CallLeg(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "call_legs"
    __table_args__ = (Index("ix_call_legs_call_id", "call_id"),)

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    call_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False
    )
    leg_type: Mapped[str] = mapped_column(String(16), nullable=False)  # agent | customer
    party_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_leg_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    call: Mapped["Call"] = relationship(back_populates="legs", lazy="raise")


class CallRecording(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "call_recordings"
    __table_args__ = (
        UniqueConstraint("call_id", name="uq_call_recordings_call_id"),
        Index("ix_call_recordings_org_branch", "organization_id", "branch_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    call_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False
    )
    storage_backend: Mapped[str] = mapped_column(String(24), nullable=False, default="minio")
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False, default="audio/wav")
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    availability_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    provider_source_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)

    call: Mapped["Call"] = relationship(back_populates="recording", lazy="raise")


class CallDisposition(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "call_dispositions"
    __table_args__ = (
        UniqueConstraint("call_id", name="uq_call_dispositions_call_id"),
        Index("ix_call_dispositions_org_branch", "organization_id", "branch_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    call_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False
    )
    lead_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True
    )
    submitted_by_user_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    disposition: Mapped[str] = mapped_column(String(40), nullable=False)
    satisfaction_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_ai_auto_filled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    followup_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    call: Mapped["Call"] = relationship(back_populates="disposition", lazy="raise")


class CallEvent(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "call_events"
    __table_args__ = (
        UniqueConstraint("dedup_key", name="uq_call_events_dedup_key"),
        Index("ix_call_events_provider_call_id", "provider_call_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    call_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("calls.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    provider_call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    dedup_key: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    raw_payload_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
