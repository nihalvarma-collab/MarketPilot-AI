"""Structured input/output schemas for the Social Media Agent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief
from marketpilot.agents.content_copywriting.schemas import ContentPackage
from marketpilot.agents.creative_direction.schemas import CreativeBriefPackage

SocialPlatform = Literal["instagram", "facebook", "linkedin", "x", "tiktok"]


class SocialMediaInput(BaseModel):
    """Structured context for drafting platform-specific social content."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    strategy_brief: CampaignStrategyBrief
    content_package: ContentPackage | None = None
    creative_brief: CreativeBriefPackage | None = None


class SocialPostDraft(BaseModel):
    """Single draft social post requiring human approval before simulated publish."""

    model_config = ConfigDict(frozen=True)

    post_id: str = Field(min_length=2, max_length=64)
    platform: SocialPlatform
    content_type: str = Field(min_length=2, max_length=64)
    caption: str = Field(min_length=10, max_length=2200)
    hashtags: tuple[str, ...] = ()
    schedule_note: str = Field(min_length=5, max_length=200)
    cta: str = Field(min_length=2, max_length=120)
    requires_approval: bool = True


class SimulatedSocialPayload(BaseModel):
    """Draft simulated payload queued only for future approved ToolPolicyEngine execution."""

    model_config = ConfigDict(frozen=True)

    tool_name: Literal["sim_publish_social"] = "sim_publish_social"
    action_type: Literal["social_post"] = "social_post"
    post_id: str = Field(min_length=2, max_length=64)
    platform: SocialPlatform
    caption: str = Field(min_length=10, max_length=2200)
    hashtags: tuple[str, ...] = ()
    is_simulated: Literal[True] = True


class SocialMediaPlan(BaseModel):
    """Validated social content calendar and draft publishing payloads."""

    model_config = ConfigDict(frozen=True)

    platform: str = Field(min_length=2, max_length=64)
    posts: tuple[SocialPostDraft, ...] = Field(min_length=1)
    captions: tuple[str, ...] = Field(min_length=1)
    hashtags: tuple[str, ...] = ()
    content_type: str = Field(min_length=2, max_length=64)
    schedule_notes: tuple[str, ...] = Field(min_length=1)
    campaign_alignment: str = Field(min_length=10, max_length=400)
    simulated_action_payloads: tuple[SimulatedSocialPayload, ...] = Field(min_length=1)
    is_simulated: bool = True
