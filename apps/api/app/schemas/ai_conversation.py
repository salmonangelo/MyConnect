from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AIChannel = Literal["text", "browser_voice", "exotel_voice", "tone_voice"]
AISessionStatus = Literal[
    "active",
    "awaiting_human",
    "taken_over",
    "completed",
    "terminated_kill_switch",
    "blocked_dnc",
    "blocked_no_consent",
    "failed",
]
QualificationStatus = Literal["unqualified", "in_progress", "qualified", "not_interested"]
NextRecommendedAction = Literal[
    "continue_qualification",
    "schedule_trial",
    "schedule_followup",
    "human_takeover",
    "mark_dnc",
    "close_not_interested",
]


class AILeadExtraction(BaseModel):
    """Validated internal lead qualification extraction from AI output."""

    model_config = ConfigDict(extra="ignore")

    customer_name: str | None = Field(default=None, max_length=160)
    fitness_goal: str | None = Field(default=None, max_length=160)
    membership_interest: str | None = Field(default=None, max_length=160)
    preferred_time: str | None = Field(default=None, max_length=80)
    preferred_days: str | None = Field(default=None, max_length=120)
    budget: str | None = Field(default=None, max_length=100)
    location_preference: str | None = Field(default=None, max_length=160)
    trial_interest: bool | None = None
    intent: str | None = Field(default=None, max_length=120)
    qualification_status: QualificationStatus = "in_progress"
    missing_information: list[str] = Field(default_factory=list, max_length=20)
    next_recommended_action: NextRecommendedAction = "continue_qualification"
    requires_human: bool = False
    escalation_reason: str | None = Field(default=None, max_length=255)


class AIModelStructuredOutput(BaseModel):
    """Strict dual-output envelope expected from the LLM."""

    model_config = ConfigDict(extra="ignore")

    reply: str = Field(min_length=1, max_length=1500)
    extraction: AILeadExtraction = Field(default_factory=AILeadExtraction)


class AISessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: str = Field(min_length=1, max_length=64)
    language: str | None = Field(default=None, min_length=2, max_length=16)
    initial_message: str | None = Field(default=None, min_length=1, max_length=2000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=64)


class AISendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=2000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=64)


class AITakeoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=255)
    note: str | None = Field(
        default=None,
        max_length=1000,
        description="Internal CRM handover note; never exposed in conversation message history.",
    )


class AIMessageResponse(BaseModel):
    id: str
    organization_id: str
    session_id: str
    role: str
    content_text: str
    stt_latency_ms: int | None = None
    llm_latency_ms: int | None = None
    tts_latency_ms: int | None = None
    created_at: datetime


class AISessionResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    team_id: str | None = None
    lead_id: str
    customer_id: str
    assigned_user_id: str | None = None
    call_id: str | None = None
    tone_call_id: str | None = None
    channel: str
    direction: str
    provider: str
    status: str
    language: str
    turn_count: int
    summary: str | None = None
    extracted_intent_json: dict[str, Any] | None = None
    recommended_disposition: str | None = None
    takeover_reason: str | None = None
    taken_over_by_user_id: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AISessionDetailResponse(AISessionResponse):
    messages: list[AIMessageResponse] = Field(default_factory=list)


class AITurnResponse(BaseModel):
    session: AISessionResponse
    user_message: AIMessageResponse
    assistant_message: AIMessageResponse
    extraction: AILeadExtraction
    idempotent_replay: bool = False


class AIBrowserVoiceSessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: str = Field(min_length=1, max_length=64)
    language: str | None = Field(default=None, min_length=2, max_length=16)


class AIBrowserVoiceSessionResponse(BaseModel):
    session: AISessionDetailResponse
    greeting_text: str
    audio_base64: str
    audio_mime_type: str = "audio/wav"
    tts_latency_ms: int = 0


class AIVoiceTurnResponse(BaseModel):
    session: AISessionResponse
    user_message: AIMessageResponse
    assistant_message: AIMessageResponse
    extraction: AILeadExtraction
    transcript: str
    stt_latency_ms: int = 0
    llm_latency_ms: int = 0
    tts_latency_ms: int = 0
    audio_base64: str
    audio_mime_type: str = "audio/wav"
    idempotent_replay: bool = False


class AIAgentConfigResponse(BaseModel):
    id: str
    organization_id: str
    is_enabled: bool
    kill_switch_active: bool
    text_enabled: bool
    browser_voice_enabled: bool
    exotel_voice_enabled: bool
    tone_voice_enabled: bool
    default_language: str
    tts_speaker: str
    respect_business_hours: bool
    max_attempts_per_lead: int
    cooldown_minutes: int


class AIAgentConfigUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_enabled: bool | None = None
    text_enabled: bool | None = None
    browser_voice_enabled: bool | None = None
    exotel_voice_enabled: bool | None = None
    tone_voice_enabled: bool | None = None
    default_language: str | None = Field(default=None, min_length=2, max_length=16)
    tts_speaker: str | None = Field(default=None, min_length=2, max_length=40)
    respect_business_hours: bool | None = None
    max_attempts_per_lead: int | None = Field(default=None, ge=1, le=20)
    cooldown_minutes: int | None = Field(default=None, ge=0, le=10080)


class ToneOutboundCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: str = Field(min_length=1, max_length=64)
    number_id: str | None = Field(default=None, min_length=1, max_length=128)
    language: str | None = Field(default=None, min_length=2, max_length=16)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=64)


class ToneOutboundCallResponse(BaseModel):
    session: AISessionDetailResponse
    tone_call_id: str
    tone_status: str
    number_id: str
    idempotent_replay: bool = False


class TwilioOutboundCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: str = Field(min_length=1, max_length=64)
    language: str | None = Field(default=None, min_length=2, max_length=16)


class TwilioOutboundCallResponse(BaseModel):
    session: AISessionDetailResponse
    twilio_call_sid: str
    twilio_status: str
    from_number: str
    to_number: str


class ExotelOutboundCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: str = Field(min_length=1, max_length=64)
    language: str | None = Field(default=None, min_length=2, max_length=16)


class ExotelOutboundCallResponse(BaseModel):
    session: AISessionDetailResponse
    exotel_call_sid: str
    exotel_status: str
    caller_id: str
    to_number: str
