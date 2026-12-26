"""Structured input/output schemas for the Creative Direction Agent."""

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief
from marketpilot.agents.content_copywriting.schemas import ContentPackage


class CreativeDirectionInput(BaseModel):
    """Structured context combining strategy and optional copy for visual direction."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    strategy_brief: CampaignStrategyBrief
    content_package: ContentPackage | None = None


class CreativeConcept(BaseModel):
    """Single text-based visual direction concept (no paid image API call)."""

    model_config = ConfigDict(frozen=True)

    concept_id: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=3, max_length=140)
    channel: str = Field(min_length=2, max_length=64)
    visual_direction: str = Field(min_length=10, max_length=500)
    composition_note: str = Field(min_length=5, max_length=300)
    image_prompt: str = Field(min_length=10, max_length=600)


class AssetRequirement(BaseModel):
    """Production format specification for a creative asset."""

    model_config = ConfigDict(frozen=True)

    asset_type: str = Field(min_length=2, max_length=80)
    dimensions_or_ratio: str = Field(min_length=2, max_length=64)
    channel: str = Field(min_length=2, max_length=64)
    notes: str = Field(min_length=5, max_length=240)


class CreativeBriefPackage(BaseModel):
    """Text-only creative brief awaiting human approval."""

    model_config = ConfigDict(frozen=True)

    concepts: tuple[CreativeConcept, ...] = Field(min_length=1)
    creative_rationale: str = Field(min_length=10, max_length=600)
    visual_guidelines: tuple[str, ...] = Field(min_length=1)
    color_palette: tuple[str, ...] = Field(min_length=1)
    typography_guidance: tuple[str, ...] = Field(min_length=1)
    image_prompts: tuple[str, ...] = Field(min_length=1)
    composition_notes: tuple[str, ...] = Field(min_length=1)
    asset_requirements: tuple[AssetRequirement, ...] = Field(min_length=1)
    is_simulated: bool = True
