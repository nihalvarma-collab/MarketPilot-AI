"""Typed shared workflow state, input/output contracts, and trace records."""

from decimal import Decimal
from enum import StrEnum
from typing import Any, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import (
    AgentOutput,
    BusinessProfileInput,
    CampaignRequest,
)
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief
from marketpilot.agents.content_copywriting.schemas import ContentPackage
from marketpilot.agents.market_research.schemas import MarketResearchReport
from marketpilot.core.tenant import TenantContext, WorkspaceMode


class MarketResearchOutput(AgentOutput[MarketResearchReport]):
    """Concrete checkpoint-safe AgentOutput envelope for Market Research."""


class CampaignStrategyOutput(AgentOutput[CampaignStrategyBrief]):
    """Concrete checkpoint-safe AgentOutput envelope for Campaign Strategy."""


class ContentCopywritingOutput(AgentOutput[ContentPackage]):
    """Concrete checkpoint-safe AgentOutput envelope for Content & Copywriting."""


class WorkflowStatus(StrEnum):
    """Lifecycle status of an orchestrated campaign workflow run."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExecutionStepRecord(BaseModel):
    """Trace record emitted for each orchestrator step or agent attempt."""

    model_config = ConfigDict(frozen=True)

    step_number: int = Field(ge=1)
    node_name: str = Field(min_length=1)
    agent_id: str | None = None
    attempt_number: int = Field(ge=1)
    status: str = Field(min_length=1)
    error_code: str | None = None
    error_message: str | None = None
    latency_ms: int = Field(ge=0, default=0)
    input_tokens: int = Field(ge=0, default=0)
    output_tokens: int = Field(ge=0, default=0)
    is_simulated: bool = True


class WorkflowInput(BaseModel):
    """Validated entry payload passed into the Master AI Orchestrator."""

    model_config = ConfigDict(frozen=True)

    tenant_context: TenantContext
    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    correlation_id: str = Field(min_length=1, max_length=128)
    include_copywriting: bool = True
    kill_switch_active: bool = False
    max_retries_per_agent: int = Field(default=2, ge=0, le=5)
    max_agent_steps: int = Field(default=15, ge=1, le=50)


class FinalWorkflowOutput(BaseModel):
    """Structured result returned when the Master Orchestrator terminates."""

    model_config = ConfigDict(frozen=True)

    workflow_run_id: str
    correlation_id: str
    status: WorkflowStatus
    workspace_mode: WorkspaceMode
    is_simulated: bool
    brand_name: str
    campaign_goal: str
    research_report: MarketResearchReport | None = None
    strategy_brief: CampaignStrategyBrief | None = None
    content_package: ContentPackage | None = None
    requires_approval: bool = False
    warnings: tuple[str, ...] = ()
    risk_flags: tuple[str, ...] = ()
    error: dict[str, Any] | None = None
    total_input_tokens: int = Field(ge=0, default=0)
    total_output_tokens: int = Field(ge=0, default=0)
    total_estimated_cost_usd: Decimal = Field(ge=Decimal("0"), default=Decimal("0.000000"))
    step_count: int = Field(ge=0, default=0)
    execution_trace: tuple[ExecutionStepRecord, ...] = ()


class WorkflowState(TypedDict, total=False):
    """Typed shared state carried across LangGraph nodes."""

    workflow_run_id: str
    correlation_id: str
    tenant_context: TenantContext
    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    include_copywriting: bool
    kill_switch_active: bool
    max_retries_per_agent: int
    max_agent_steps: int
    status: WorkflowStatus
    is_simulated: bool
    step_count: int
    attempt_counts: dict[str, int]
    research_output: MarketResearchOutput | None
    strategy_output: CampaignStrategyOutput | None
    copywriting_output: ContentCopywritingOutput | None
    pending_retry_node: str | None
    last_error: dict[str, Any] | None
    warnings: list[str]
    execution_trace: list[ExecutionStepRecord]
    final_output: FinalWorkflowOutput | None
