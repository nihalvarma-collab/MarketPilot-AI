"""Campaign, content asset, and audit log DTOs."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CampaignStatus = Literal["draft", "active", "paused", "completed", "archived"]


class CampaignCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    objective: str = Field(min_length=5, max_length=2000)
    budget_cap_usd: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))


class CampaignUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=200)
    objective: str | None = Field(default=None, min_length=5, max_length=2000)
    status: CampaignStatus | None = None
    budget_cap_usd: Decimal | None = Field(default=None, ge=Decimal("0"))


class CampaignResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    workspace_id: str
    name: str
    objective: str
    status: str
    is_simulated: bool
    budget_cap_usd: str
    created_by: str | None = None
    created_at: datetime | None = None


class ContentAssetVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=240)
    body_json: dict[str, Any]


class ContentAssetResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    workspace_id: str
    campaign_id: str
    source_output_id: str | None = None
    parent_asset_id: str | None = None
    asset_type: str
    channel: str
    version: int
    status: str
    title: str
    body_json: dict[str, Any]
    content_hash: str
    is_simulated: bool
    created_at: datetime | None = None


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    workspace_id: str
    actor_type: str
    actor_id: str
    action: str
    target_type: str
    target_id: str | None = None
    correlation_id: str
    is_simulated: bool
    metadata_json: dict[str, Any]
    created_at: datetime | None = None
