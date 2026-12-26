"""Structured input/output schemas for the SEO Keyword Agent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.audience_persona.schemas import AudiencePersonaReport
from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.market_research.schemas import MarketResearchReport

SearchIntentType = Literal["informational", "commercial", "transactional", "navigational"]


class SeoKeywordCluster(BaseModel):
    """Single deterministic or researched SEO keyword cluster."""

    model_config = ConfigDict(frozen=True)

    cluster_name: str = Field(min_length=3, max_length=120)
    search_intent: SearchIntentType
    primary_keyword: str = Field(min_length=2, max_length=120)
    secondary_keywords: tuple[str, ...] = Field(min_length=1)
    simulated_monthly_volume: int = Field(ge=0)
    target_page_title: str = Field(min_length=5, max_length=120)
    meta_description: str = Field(min_length=10, max_length=200)


class SeoKeywordInput(BaseModel):
    """Structured context passed into the SEO Keyword Agent."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    research_report: MarketResearchReport
    audience_report: AudiencePersonaReport | None = None


class SeoKeywordPlan(BaseModel):
    """Validated SEO keyword cluster and editorial metadata plan."""

    model_config = ConfigDict(frozen=True)

    primary_keywords: tuple[str, ...] = Field(min_length=1)
    secondary_keywords: tuple[str, ...] = Field(min_length=1)
    keyword_clusters: tuple[SeoKeywordCluster, ...] = Field(min_length=1)
    search_intent: dict[str, SearchIntentType]
    pillar_topics: tuple[str, ...] = Field(min_length=1)
    cluster_topics: tuple[str, ...] = Field(min_length=1)
    meta_titles: tuple[str, ...] = Field(min_length=1)
    meta_descriptions: tuple[str, ...] = Field(min_length=1)
    internal_linking: tuple[str, ...] = Field(min_length=1)
    data_origin: Literal["simulated_demo", "live_research"]
    disclaimer: str = Field(
        default=(
            "All search volumes and keyword clusters are fictional Demo Mode fixtures — "
            "not live SEO or Search Console data."
        ),
        min_length=10,
        max_length=300,
    )
