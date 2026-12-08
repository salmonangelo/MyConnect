from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FollowUpStatus = Literal["Pending", "Due", "Overdue", "Completed", "Cancelled"]


class FollowUpCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: str
    title: str = Field(min_length=2, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    due_at: datetime
    assigned_to_user_id: str | None = None


class FollowUpUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    due_at: datetime | None = None
    status: FollowUpStatus | None = None


class FollowUpReassignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned_to_user_id: str


class FollowUpResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    team_id: str | None = None
    lead_id: str
    customer_id: str
    customer_name: str | None = None
    customer_phone_e164: str | None = None
    assigned_to_user_id: str
    assigned_to_name: str | None = None
    created_by_user_id: str
    title: str
    notes: str | None = None
    due_at: datetime
    status: str
    reminder_sent_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class NotificationResponse(BaseModel):
    id: str
    event_type: str
    title: str
    body: str
    entity_type: str | None = None
    entity_id: str | None = None
    is_read: bool
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str | None = None
    actor_user_id: str | None = None
    actor_name: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    status: str
    ip_address: str | None = None
    metadata_json: dict | None = None
    created_at: datetime
