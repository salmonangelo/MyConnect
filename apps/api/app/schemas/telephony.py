from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CallStatus = Literal[
    "queued",
    "ringing",
    "connected",
    "completed",
    "missed",
    "busy",
    "failed",
    "no_answer",
    "cancelled",
]
DispositionValue = Literal[
    "Interested",
    "Not Interested",
    "Follow-up Required",
    "Converted",
    "Invalid Number",
    "Call Back Later",
]


class TelephonyNumberResponse(BaseModel):
    id: str
    direction: Literal["incoming", "outgoing"]
    phone_e164: str
    exophone_sid: str | None = None
    label: str | None = None
    is_active: bool


class TelephonyConfigResponse(BaseModel):
    id: str
    organization_id: str
    provider_type: Literal["simulator", "exotel"]
    exotel_region: str
    exotel_account_sid: str | None = None
    exotel_api_key_masked: str | None = None
    exotel_api_token_masked: str | None = None
    exotel_subdomain: str | None = None
    webhook_token_masked: str | None = None
    recording_enabled: bool
    recording_channels: str
    is_active: bool
    last_health_check_at: datetime | None = None
    last_health_status: str | None = None
    numbers: list[TelephonyNumberResponse] = []


class TelephonyConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_type: Literal["simulator", "exotel"]
    exotel_region: Literal["in", "sg"] = "in"
    exotel_account_sid: str | None = Field(default=None, max_length=64)
    exotel_api_key: str | None = Field(default=None, max_length=256)
    exotel_api_token: str | None = Field(default=None, max_length=256)
    exotel_subdomain: str | None = Field(default=None, max_length=128)
    webhook_token: str | None = Field(default=None, min_length=8, max_length=128)
    recording_enabled: bool = True
    recording_channels: Literal["single", "dual"] = "dual"


class TelephonyNumbersUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incoming_phone: str = Field(min_length=7, max_length=32)
    outgoing_phone: str = Field(min_length=7, max_length=32)
    incoming_exophone_sid: str | None = Field(default=None, max_length=64)
    outgoing_exophone_sid: str | None = Field(default=None, max_length=64)
    incoming_label: str | None = Field(default="Central Incoming ExoPhone", max_length=80)
    outgoing_label: str | None = Field(default="Central Outgoing ExoPhone", max_length=80)


class TelephonyHealthResponse(BaseModel):
    provider: str
    healthy: bool
    message: str
    checked_at: datetime


class CallInitiateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: str


class CallSimulateEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ringing", "connected", "completed", "busy", "no_answer", "failed", "missed"]
    duration_seconds: int = Field(default=42, ge=0, le=36000)


class SimulatedIncomingCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caller_phone: str = Field(min_length=7, max_length=32)


class FollowUpInlineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=200)
    due_at: datetime
    notes: str | None = Field(default=None, max_length=1000)


class DispositionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disposition: DispositionValue
    satisfaction_score: int | None = Field(default=None, ge=1, le=5)
    summary: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    follow_up: FollowUpInlineCreate | None = None


class CallLegResponse(BaseModel):
    id: str
    leg_type: str
    party_e164: str
    status: str
    duration_seconds: int


class CallDispositionResponse(BaseModel):
    id: str
    disposition: str
    satisfaction_score: int | None = None
    summary: str | None = None
    notes: str | None = None
    is_ai_auto_filled: bool = False
    followup_at: datetime | None = None
    submitted_by_user_id: str
    created_at: datetime


class CallEventResponse(BaseModel):
    id: str
    event_type: str
    provider: str
    created_at: datetime


class CallResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    team_id: str | None = None
    lead_id: str | None = None
    customer_id: str | None = None
    customer_name: str | None = None
    employee_user_id: str | None = None
    employee_name: str | None = None
    direction: str
    provider: str
    provider_call_id: str | None = None
    from_e164: str
    to_e164: str
    caller_id_e164: str
    status: str
    started_at: datetime | None = None
    answered_at: datetime | None = None
    ended_at: datetime | None = None
    duration_seconds: int
    disposition_required: bool
    disposition_status: str
    is_ai_call: bool = False
    ai_transcript: str | None = None
    ai_extracted_json: dict[str, Any] | None = None
    recording_url: str | None = None
    recording_available: bool = False
    disposition: CallDispositionResponse | None = None
    created_at: datetime


class AICallInitiateResponse(BaseModel):
    call_id: str
    status: str
    provider: str
    call_status: str
    disposition_status: str
    recording_saved: bool = False
    extracted: dict[str, Any] | None = None
    fallback_used: bool = False
    message: str | None = None


class CallDetailResponse(CallResponse):
    legs: list[CallLegResponse] = []
    events: list[CallEventResponse] = []


class PaginatedCallsResponse(BaseModel):
    items: list[CallResponse]
    total: int
    page: int
    page_size: int


class RecordingAccessUrlResponse(BaseModel):
    call_id: str
    stream_url: str
    expires_in_seconds: int
    mime_type: str
