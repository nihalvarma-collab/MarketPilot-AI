"""Organization, membership, workspace, and business profile DTOs."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from marketpilot.core.tenant import Role


class OrganizationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9-]+$")
    workspace_name: str = Field(default="Demo Workspace", min_length=2, max_length=200)


class OrganizationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    global_paused: bool | None = None


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    slug: str
    plan_tier: str
    global_paused: bool
    created_at: datetime | None = None


class MemberAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: Role


class MemberRoleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Role


class MembershipResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    user_id: str
    role: str
    created_at: datetime | None = None


class WorkspaceCreateRequest(BaseModel):
    """Creates a Demo Mode workspace only (REAL mode locked until Phase 11)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    monthly_budget_cap_usd: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    max_agent_steps_per_run: int = Field(default=15, ge=1, le=50)


class WorkspaceLimitsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monthly_budget_cap_usd: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_agent_steps_per_run: int | None = Field(default=None, ge=1, le=50)


class KillSwitchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    name: str
    workspace_mode: str
    monthly_budget_cap_usd: str
    max_agent_steps_per_run: int
    kill_switch_active: bool
    created_at: datetime | None = None


class BusinessProfileUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_name: str = Field(min_length=2, max_length=200)
    industry: str = Field(min_length=2, max_length=200)
    tagline: str = Field(default="", max_length=200)
    brand_voice: list[str] = Field(default_factory=list, max_length=20)
    products_services: list[str] = Field(default_factory=list, max_length=50)
    target_markets: list[str] = Field(default_factory=list, max_length=50)
    prohibited_claims: list[str] = Field(default_factory=list, max_length=50)


class BusinessProfileResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    workspace_id: str
    brand_name: str
    industry: str
    tagline: str
    brand_voice: list[str]
    products_services: list[str]
    target_markets: list[str]
    prohibited_claims: list[str]
    is_simulated: bool
    workspace_mode: str = "demo"
    updated_at: datetime | None = None


def to_uuid_str(value: UUID | None) -> str | None:
    return str(value) if value is not None else None
