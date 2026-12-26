"""Structured input/output schemas for the Campaign Strategy Agent."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.audience_persona.schemas import AudiencePersonaReport
from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.market_research.schemas import MarketResearchReport
from marketpilot.agents.seo_keyword.schemas import SeoKeywordPlan


class CampaignStrategyInput(BaseModel):
    """Structured context combining business goals with upstream market research."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    research_report: MarketResearchReport | None = None
    audience_report: AudiencePersonaReport | None = None
    seo_plan: SeoKeywordPlan | None = None


class ChannelAllocation(BaseModel):
    """Budget allocation and rationale for a single marketing channel."""

    model_config = ConfigDict(frozen=True)

    channel: str = Field(min_length=2, max_length=64)
    share_percent: int = Field(ge=1, le=100)
    allocated_budget_usd: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    rationale: str = Field(min_length=5, max_length=300)


class KpiTarget(BaseModel):
    """Measurable campaign target linked to the strategy."""

    model_config = ConfigDict(frozen=True)

    metric: str = Field(min_length=2, max_length=80)
    target_value: str = Field(min_length=1, max_length=80)
    measurement_note: str = Field(min_length=5, max_length=200)


class CampaignStrategyBrief(BaseModel):
    """Validated campaign blueprint handed to Content & Copywriting."""

    model_config = ConfigDict(frozen=True)

    campaign_name: str = Field(min_length=3, max_length=120)
    objective: str = Field(min_length=10, max_length=400)
    core_message: str = Field(min_length=5, max_length=300)
    target_segment_summary: str = Field(min_length=5, max_length=400)
    channel_plan: tuple[ChannelAllocation, ...] = Field(min_length=1)
    timeline_milestones: tuple[str, ...] = Field(min_length=1)
    kpis: tuple[KpiTarget, ...] = Field(min_length=1)
    success_criteria: str = Field(min_length=5, max_length=300)
