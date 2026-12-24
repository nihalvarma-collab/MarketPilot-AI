"""Approval request and decision DTOs (never accept client-supplied decider_role)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.tools.simulated_sink import SimulatedActionType


class ApprovalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_type: SimulatedActionType
    tool_name: str = Field(min_length=2, max_length=64)
    agent_id: str = Field(min_length=2, max_length=64)
    payload: dict[str, Any]
    content_asset_id: UUID | None = None
    expires_in_hours: int = Field(default=72, ge=1, le=168)


class ApprovalDecisionRequest(BaseModel):
    """Decision input strictly omitting decider_role (derived server-side)."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    expected_payload_sha256: str = Field(min_length=64, max_length=64)
    notes: str = Field(default="", max_length=1000)


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    workspace_id: str
    workflow_run_id: str
    content_asset_id: str | None = None
    checkpoint_thread_id: str | None = None
    idempotency_key: str | None = None
    action_type: str
    status: str
    payload_sha256: str
    requested_by_user_id: str | None = None
    decided_by_user_id: str | None = None
    decision_notes: str | None = None
    is_simulated: bool
    expires_at: datetime
    decided_at: datetime | None = None
    created_at: datetime | None = None


class ApprovalDecisionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    approval: ApprovalResponse
    flow_status: str
    is_simulated: bool = True
    external_network_called: bool = False
