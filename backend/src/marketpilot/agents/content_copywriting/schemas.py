"""Structured input/output schemas for the Content & Copywriting Agent."""

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief
from marketpilot.agents.market_research.schemas import MarketResearchReport


class ContentCopywritingInput(BaseModel):
    """Structured context combining strategy brief and market insights."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    research_report: MarketResearchReport | None = None
    strategy_brief: CampaignStrategyBrief


class CopyAsset(BaseModel):
    """A single draft marketing copy asset (never auto-published)."""

    model_config = ConfigDict(frozen=True)

    asset_id: str = Field(min_length=2, max_length=64)
    asset_type: str = Field(min_length=2, max_length=64)
    channel: str = Field(min_length=2, max_length=64)
    headline: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=10, max_length=4000)
    cta: str = Field(min_length=2, max_length=120)
    variant_label: str = Field(default="A", max_length=16)
    tone_notes: str = Field(default="", max_length=200)


class ContentPackage(BaseModel):
    """Collection of draft copy assets awaiting human review."""

    model_config = ConfigDict(frozen=True)

    campaign_name: str = Field(min_length=3, max_length=120)
    assets: tuple[CopyAsset, ...] = Field(min_length=1)
    brand_voice_notes: str = Field(min_length=5, max_length=400)
