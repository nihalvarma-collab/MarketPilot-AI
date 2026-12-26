"""Workflow run, agent run, and agent output DTOs."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.orchestration.planner import WorkflowIntent


class WorkflowStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_goal: str = Field(min_length=5, max_length=500)
    budget_usd: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    duration_weeks: int = Field(default=4, ge=1, le=52)
    target_channels: tuple[str, ...] = ("instagram", "email", "blog_seo", "paid_search_sim")
    target_audience_hint: str = Field(default="", max_length=300)
    include_copywriting: bool = True
    workflow_intent: WorkflowIntent | None = None
    seed_key: str | None = Field(default=None, max_length=128)


class WorkflowRunResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    organization_id: str
    workspace_id: str
    campaign_id: str
    intent_type: str
    status: str
    is_simulated: bool
    llm_provider: str
    total_cost_usd: str
    correlation_id: str
    idempotency_key: str | None = None
    checkpoint_thread_id: str | None = None
    task_plan_json: dict[str, Any]
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    workflow_run_id: str
    agent_id: str
    agent_version: str
    status: str
    attempt_number: int
    input_tokens: int
    output_tokens: int
    latency_ms: int
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime | None = None


class AgentOutputResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    agent_run_id: str
    schema_version: str
    payload_json: dict[str, Any]
    input_artifact_ids: list[str]
    risk_flags: list[str]
    is_simulated: bool
    is_valid: bool
    created_at: datetime | None = None
