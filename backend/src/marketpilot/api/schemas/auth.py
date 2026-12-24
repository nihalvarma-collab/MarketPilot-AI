"""Auth request/response DTOs (strict extra='forbid', EmailStr, zero secret leaks)."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    organization_name: str = Field(min_length=2, max_length=200)
    workspace_name: str = Field(default="Demo Workspace", min_length=2, max_length=200)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    email: str
    full_name: str
    is_active: bool


class WorkspaceMembershipSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    workspace_mode: str
    kill_switch_active: bool


class OrganizationMembershipSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    organization_id: str
    name: str
    slug: str
    role: str
    workspaces: list[WorkspaceMembershipSummary]


class AuthResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    user: UserSummary
    token: TokenResponse
    organization_id: str | None = None
    workspace_id: str | None = None


class MeResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    user: UserSummary
    memberships: list[OrganizationMembershipSummary]
