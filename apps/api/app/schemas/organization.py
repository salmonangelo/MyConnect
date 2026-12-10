from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    timezone: str
    business_hours_json: dict | None
    is_active: bool


class BranchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    city: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    service_radius_km: int = Field(default=50, ge=1, le=2000)
    is_default_queue: bool = False
    default_caller_load_cap: int = Field(default=25, ge=1, le=500)


class BranchUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    service_radius_km: int | None = Field(default=None, ge=1, le=2000)
    is_default_queue: bool | None = None
    default_caller_load_cap: int | None = Field(default=None, ge=1, le=500)
    is_active: bool | None = None


class BranchLoadCapUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_caller_load_cap: int = Field(ge=1, le=500)
    reason: str | None = Field(default=None, max_length=300)


class BranchResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    code: str
    city: str | None
    latitude: float | None = None
    longitude: float | None = None
    service_radius_km: int = 50
    is_default_queue: bool = False
    default_caller_load_cap: int = 25
    is_active: bool
    created_at: datetime


class TeamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_id: str | None = None  # Ignored/overridden for branch_admin
    name: str = Field(min_length=2, max_length=120)
    leader_user_id: str | None = None


class TeamUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    leader_user_id: str | None = None
    is_active: bool | None = None


class TeamMemberAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str


class TeamResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    leader_user_id: str | None
    name: str
    is_active: bool
    member_user_ids: list[str] = []


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: str
    branch_id: str | None = None
    team_id: str | None = None
    extension: str | None = Field(default=None, min_length=2, max_length=16)
    phone: str | None = Field(default=None, max_length=32)
    recording_access_authorized: bool = False


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    branch_id: str | None = None
    is_active: bool | None = None
    recording_access_authorized: bool | None = None
    extension: str | None = Field(default=None, min_length=2, max_length=16)
    phone: str | None = Field(default=None, max_length=32)
    availability_status: str | None = None
    is_on_leave: bool | None = None
    max_load_cap: int | None = Field(default=None, ge=1, le=500)


class UserLoadCapUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_load_cap: int | None = Field(default=None, ge=1, le=500)
    is_on_leave: bool | None = None
    reason: str | None = Field(default=None, max_length=300)


class ExtensionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extension: str = Field(min_length=2, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    phone: str = Field(min_length=7, max_length=32)


class UserSummaryResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str | None
    branch_name: str | None = None
    role: str
    email: str
    full_name: str
    is_active: bool
    recording_access_authorized: bool
    extension: str | None = None
    phone_e164: str | None = None
    availability_status: str | None = None
    is_on_leave: bool = False
    max_load_cap: int | None = None
    team_ids: list[str] = []
    created_at: datetime
