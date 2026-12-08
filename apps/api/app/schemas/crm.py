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
