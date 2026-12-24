"""Structured input/output schemas for the Market Research Agent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest


class MarketResearchInput(BaseModel):
    """Structured context passed into the Market Research Agent."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest


class CompetitorSnapshot(BaseModel):
    """Concise competitor positioning summary."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=2, max_length=120)
    positioning: str = Field(min_length=5, max_length=300)
    strength: str = Field(min_length=3, max_length=200)
    gap_opportunity: str = Field(min_length=3, max_length=200)


class MarketResearchReport(BaseModel):
    """Validated research findings passed downstream to Campaign Strategy."""

    model_config = ConfigDict(frozen=True)

    market_summary: str = Field(min_length=10, max_length=1000)
    key_trends: tuple[str, ...] = Field(min_length=1)
    competitors: tuple[CompetitorSnapshot, ...] = Field(min_length=1)
    opportunities: tuple[str, ...] = Field(min_length=1)
    swot_highlights: tuple[str, ...] = Field(min_length=1)
    confidence_note: str = Field(min_length=5, max_length=300)
    data_origin: Literal["simulated_demo", "live_research"]
