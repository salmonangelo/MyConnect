from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AIChannel = Literal["text", "browser_voice", "exotel_voice"]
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
    llm_latency_ms: int | None = None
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
