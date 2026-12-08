from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    organization_slug: str | None = Field(default=None, max_length=80)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(default=None, max_length=512)


class UserProfileResponse(BaseModel):
    id: str
    organization_id: str
    organization_name: str
    organization_slug: str
    branch_id: str | None
    branch_name: str | None
    role: str
    permissions: list[str]
    email: str
    full_name: str
    is_active: bool
    recording_access_authorized: bool
    extension: str | None = None
    phone_e164: str | None = None
    team_ids: list[str] = []


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserProfileResponse


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in: int
