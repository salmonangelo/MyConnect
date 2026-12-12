from datetime import datetime

from sqlalchemy import (
    CHAR,
    JSON,
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, UUIDPrimaryKeyMixin, utc_now


class AIAgentConfig(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-level AI lead-calling configuration and kill switch state."""

    __tablename__ = "ai_agent_configs"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_ai_agent_configs_org"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    kill_switch_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    text_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    browser_voice_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exotel_voice_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tone_voice_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en-IN")
    tts_speaker: Mapped[str] = mapped_column(String(40), nullable=False, default="shubh")
    respect_business_hours: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_attempts_per_lead: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    system_prompt_override: Mapped[str | None] = mapped_column(Text, nullable=True)
    sarvam_api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_user_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AICallSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tenant-scoped AI conversation session across text, browser voice, or Exotel."""

    __tablename__ = "ai_call_sessions"
    __table_args__ = (
        Index("ix_ai_sessions_org_branch_status", "organization_id", "branch_id", "status"),
        Index("ix_ai_sessions_org_lead_created", "organization_id", "lead_id", "created_at"),
        Index("ix_ai_sessions_assigned_status", "assigned_user_id", "status"),
        Index("ix_ai_sessions_org_tone_call_id", "organization_id", "tone_call_id"),
        UniqueConstraint(
            "organization_id", "tone_idempotency_key", name="uq_ai_sessions_org_tone_idem"
        ),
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
    lead_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_user_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    call_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("calls.id", ondelete="SET NULL"), nullable=True
    )
    tone_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tone_number_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tone_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="text")
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="outbound")
    provider: Mapped[str] = mapped_column(String(24), nullable=False, default="mock")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en-IN")
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_intent_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    recommended_disposition: Mapped[str | None] = mapped_column(String(40), nullable=True)
    takeover_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    taken_over_by_user_id: Mapped[str | None] = mapped_column(
        CHAR(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    messages: Mapped[list["AIMessage"]] = relationship(back_populates="session", lazy="raise")


class AIMessage(Base, UUIDPrimaryKeyMixin):
    """Individual message or turn within an AI lead-calling session."""

    __tablename__ = "ai_messages"
    __table_args__ = (
        Index("ix_ai_messages_session_created", "session_id", "created_at"),
        Index("ix_ai_messages_org_session", "organization_id", "session_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        CHAR(36), ForeignKey("ai_call_sessions.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    audio_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    stt_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tts_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    session: Mapped["AICallSession"] = relationship(back_populates="messages", lazy="raise")
