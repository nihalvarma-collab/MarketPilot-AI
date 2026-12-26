"""Structured input/output schemas for the Audience Persona Agent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.market_research.schemas import MarketResearchReport


class AudiencePersonaInput(BaseModel):
    """Structured context combining business goals and market research."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    research_report: MarketResearchReport


class PersonaProfile(BaseModel):
    """Actionable fictional/ICP customer persona derived from campaign context."""

    model_config = ConfigDict(frozen=True)

    persona_id: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    role_or_lifestyle: str = Field(min_length=3, max_length=200)
    demographics: str = Field(min_length=3, max_length=240)
    goals: tuple[str, ...] = Field(min_length=1)
    pain_points: tuple[str, ...] = Field(min_length=1)
    buying_objections: tuple[str, ...] = Field(min_length=1)
    messaging_angles: tuple[str, ...] = Field(min_length=1)
    preferred_channels: tuple[str, ...] = Field(min_length=1)
    campaign_fit_note: str = Field(min_length=5, max_length=300)


class AudiencePersonaReport(BaseModel):
    """Validated customer segmentation and persona package."""

    model_config = ConfigDict(frozen=True)

    personas: tuple[PersonaProfile, ...] = Field(min_length=1)
    primary_segment: str = Field(min_length=5, max_length=300)
    demographics: tuple[str, ...] = Field(min_length=1)
    customer_goals: tuple[str, ...] = Field(min_length=1)
    pain_points: tuple[str, ...] = Field(min_length=1)
    buying_objections: tuple[str, ...] = Field(min_length=1)
    messaging_angles: tuple[str, ...] = Field(min_length=1)
    channel_preferences: tuple[str, ...] = Field(min_length=1)
    data_origin: Literal["simulated_demo", "live_research"]
