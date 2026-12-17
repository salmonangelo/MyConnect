from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

LeadStatus = Literal[
    "New",
    "Assigned",
    "Contacted",
    "Interested",
    "Not Interested",
    "Follow-up",
    "Converted",
    "Lost",
    "Trial booked",
    "Visited",
    "Joined",
    "Not interested",
]
LeadPriority = Literal["low", "medium", "high", "urgent"]


class CustomerResponse(BaseModel):
    id: str
    organization_id: str
    full_name: str
    phone_e164: str
    alternate_phone_e164: str | None = None
    email: str | None = None
    company: str | None = None
    city: str | None = None
    notes: str | None = None
    do_not_call: bool = False
    dnc_reason: str | None = None
    dnc_marked_at: datetime | None = None
    created_at: datetime


class LeadCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=160)
    phone: str = Field(min_length=7, max_length=32)
    alternate_phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    company: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=100)
    branch_id: str | None = None
    assigned_to_user_id: str | None = None
    source: str = Field(default="manual", max_length=64)
    priority: LeadPriority = "medium"
    notes: str | None = Field(default=None, max_length=2000)


class LeadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: LeadStatus | None = None
    priority: LeadPriority | None = None
    notes: str | None = Field(default=None, max_length=2000)
    assigned_to_user_id: str | None = None


class LeadAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_ids: list[str] = Field(min_length=1, max_length=500)
    assigned_to_user_id: str
    reason: str | None = Field(default=None, max_length=500)


class PublicEnquiryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_slug: str = Field(default="slam-fitness", min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=7, max_length=32)
    age: int = Field(ge=18, le=100)
    goal: str = Field(min_length=2, max_length=160)
    location: str = Field(min_length=2, max_length=160)
    consent: Literal[True]
    website_hp: str = Field(default="", max_length=200)


class PublicEnquiryResponse(BaseModel):
    status: str
    reference_id: str
    ai_call_triggered: bool = False


class LeadResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    branch_name: str | None = None
    team_id: str | None = None
    customer_id: str
    customer_name: str
    customer_phone_e164: str
    customer_email: str | None = None
    customer_company: str | None = None
    customer_city: str | None = None
    assigned_to_user_id: str | None = None
    assigned_to_name: str | None = None
    source: str
    status: str
    priority: str
    age: int | None = None
    goal: str | None = None
    location_input: str | None = None
    pincode: str | None = None
    assignment_status: str = "assigned"
    consent_given: bool = False
    consent_at: datetime | None = None
    do_not_call: bool = False
    first_called_at: datetime | None = None
    notes: str | None = None
    last_contacted_at: datetime | None = None
    converted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedLeadsResponse(BaseModel):
    items: list[LeadResponse]
    total: int
    page: int
    page_size: int


class TimelineItemResponse(BaseModel):
    id: str
    item_type: str  # activity | call | disposition | followup
    title: str
    summary: str
    actor_name: str | None = None
    metadata: dict | None = None
    created_at: datetime


class CustomerDetailResponse(BaseModel):
    customer: CustomerResponse
    leads: list[LeadResponse]
    timeline: list[TimelineItemResponse]


class ImportPreviewRow(BaseModel):
    row_number: int
    full_name: str | None = None
    phone_raw: str | None = None
    phone_e164: str | None = None
    email: str | None = None
    company: str | None = None
    city: str | None = None
    source: str | None = None
    priority: str | None = None
    status: Literal["valid", "duplicate", "error"]
    error: str | None = None


class ImportPreviewResponse(BaseModel):
    filename: str
    file_size_bytes: int
    detected_headers: list[str]
    suggested_mapping: dict[str, str]
    total_rows: int
    valid_count: int
    duplicate_count: int
    error_count: int
    preview_rows: list[ImportPreviewRow]
    import_token: str


class ImportConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    import_token: str
    branch_id: str | None = None
    column_mapping: dict[str, str] | None = None
    skip_duplicates: bool = True
    assign_to_user_id: str | None = None


class ImportErrorResponse(BaseModel):
    row_number: int
    raw_row_json: dict
    error_message: str


class ImportJobResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    filename: str
    file_size_bytes: int
    status: str
    total_rows: int
    created_count: int
    duplicate_count: int
    error_count: int
    created_at: datetime
    completed_at: datetime | None = None
    errors: list[ImportErrorResponse] = []
