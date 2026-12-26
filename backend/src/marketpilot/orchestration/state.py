"""Typed shared workflow state, input/output contracts, and trace records."""

from decimal import Decimal
from enum import StrEnum
from typing import Any, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.analytics_optimization.schemas import (
    AnalyticsOptimizationReport,
    SimulatedChannelMetric,
)
from marketpilot.agents.audience_persona.schemas import AudiencePersonaReport
from marketpilot.agents.base import (
    AgentOutput,
    BusinessProfileInput,
    CampaignRequest,
)
from marketpilot.agents.brand_safety.schemas import BrandSafetyReviewReport
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief
from marketpilot.agents.content_copywriting.schemas import ContentPackage
from marketpilot.agents.creative_direction.schemas import CreativeBriefPackage
from marketpilot.agents.email_marketing.schemas import EmailSequencePlan
from marketpilot.agents.market_research.schemas import MarketResearchReport
from marketpilot.agents.seo_keyword.schemas import SeoKeywordPlan
from marketpilot.agents.social_media.schemas import SocialMediaPlan
from marketpilot.core.tenant import TenantContext, WorkspaceMode
from marketpilot.orchestration.planner import WorkflowIntent


class MarketResearchOutput(AgentOutput[MarketResearchReport]):
    """Concrete checkpoint-safe AgentOutput envelope for Market Research."""


class AudiencePersonaOutput(AgentOutput[AudiencePersonaReport]):
    """Concrete checkpoint-safe AgentOutput envelope for Audience & Persona."""


class SeoKeywordOutput(AgentOutput[SeoKeywordPlan]):
    """Concrete checkpoint-safe AgentOutput envelope for SEO & Keyword."""


class CampaignStrategyOutput(AgentOutput[CampaignStrategyBrief]):
    """Concrete checkpoint-safe AgentOutput envelope for Campaign Strategy."""


class ContentCopywritingOutput(AgentOutput[ContentPackage]):
    """Concrete checkpoint-safe AgentOutput envelope for Content & Copywriting."""


class CreativeDirectionOutput(AgentOutput[CreativeBriefPackage]):
    """Concrete checkpoint-safe AgentOutput envelope for Creative Direction."""


class SocialMediaOutput(AgentOutput[SocialMediaPlan]):
    """Concrete checkpoint-safe AgentOutput envelope for Social Media."""


class EmailMarketingOutput(AgentOutput[EmailSequencePlan]):
    """Concrete checkpoint-safe AgentOutput envelope for Email Marketing."""


class BrandSafetyReviewOutput(AgentOutput[BrandSafetyReviewReport]):
    """Concrete checkpoint-safe AgentOutput envelope for Brand Safety & Compliance."""


class AnalyticsOptimizationOutput(AgentOutput[AnalyticsOptimizationReport]):
    """Concrete checkpoint-safe AgentOutput envelope for Analytics & Optimization."""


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
    workflow_intent: WorkflowIntent | None = None
    include_copywriting: bool = True
    kill_switch_active: bool = False
    max_retries_per_agent: int = Field(default=2, ge=0, le=5)
    max_agent_steps: int = Field(default=25, ge=1, le=50)
    simulated_metrics: tuple[SimulatedChannelMetric, ...] = ()


class FinalWorkflowOutput(BaseModel):
    """Structured result returned when the Master Orchestrator terminates."""

    model_config = ConfigDict(frozen=True)

    workflow_run_id: str
    correlation_id: str
    intent: WorkflowIntent | None = None
    status: WorkflowStatus
    workspace_mode: WorkspaceMode
    is_simulated: bool
    brand_name: str
    campaign_goal: str
    research_report: MarketResearchReport | None = None
    audience_report: AudiencePersonaReport | None = None
    seo_plan: SeoKeywordPlan | None = None
    strategy_brief: CampaignStrategyBrief | None = None
    content_package: ContentPackage | None = None
    creative_brief: CreativeBriefPackage | None = None
    social_plan: SocialMediaPlan | None = None
    email_plan: EmailSequencePlan | None = None
    brand_safety_report: BrandSafetyReviewReport | None = None
    analytics_report: AnalyticsOptimizationReport | None = None
    requires_approval: bool = False
    warnings: tuple[str, ...] = ()
    risk_flags: tuple[str, ...] = ()
    risk_flags_by_agent: dict[str, tuple[str, ...]] = Field(default_factory=dict)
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
    workflow_intent: WorkflowIntent | None
    planned_agent_sequence: list[str]
    tenant_context: TenantContext
    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    simulated_metrics: list[SimulatedChannelMetric]
    include_copywriting: bool
    kill_switch_active: bool
    max_retries_per_agent: int
    max_agent_steps: int
    status: WorkflowStatus
    is_simulated: bool
    step_count: int
    attempt_counts: dict[str, int]
    research_output: MarketResearchOutput | None
    audience_output: AudiencePersonaOutput | None
    seo_output: SeoKeywordOutput | None
    strategy_output: CampaignStrategyOutput | None
    copywriting_output: ContentCopywritingOutput | None
    creative_output: CreativeDirectionOutput | None
    social_output: SocialMediaOutput | None
    email_output: EmailMarketingOutput | None
    brand_safety_output: BrandSafetyReviewOutput | None
    analytics_output: AnalyticsOptimizationOutput | None
    pending_retry_node: str | None
    last_error: dict[str, Any] | None
    warnings: list[str]
    execution_trace: list[ExecutionStepRecord]
    final_output: FinalWorkflowOutput | None
