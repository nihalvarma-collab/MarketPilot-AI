"""Structured input/output schemas for the Brand Safety & Compliance Agent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.content_copywriting.schemas import ContentPackage
from marketpilot.agents.creative_direction.schemas import CreativeBriefPackage
from marketpilot.agents.email_marketing.schemas import EmailSequencePlan
from marketpilot.agents.social_media.schemas import SocialMediaPlan

BrandSafetyDecision = Literal["pass", "needs_revision", "blocked"]


class BrandSafetyReviewInput(BaseModel):
    """All generated content artifacts aggregated for compliance review."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    content_package: ContentPackage | None = None
    social_plan: SocialMediaPlan | None = None
    email_plan: EmailSequencePlan | None = None
    creative_brief: CreativeBriefPackage | None = None


class BrandSafetyReviewFinding(BaseModel):
    """Single compliance, voice, or prohibited-claim finding."""

    model_config = ConfigDict(frozen=True)

    source_id: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=2, max_length=64)
    severity: Literal["low", "medium", "high", "critical"]
    message: str = Field(min_length=5, max_length=400)
    excerpt: str = Field(default="", max_length=240)


class BrandSafetyReviewReport(BaseModel):
    """Combined LLM nuance review + deterministic prohibited-claim verdict."""

    model_config = ConfigDict(frozen=True)

    decision: BrandSafetyDecision
    findings: tuple[BrandSafetyReviewFinding, ...] = ()
    deterministic_risk_flags: tuple[str, ...] = ()
    unsupported_claims: tuple[str, ...] = ()
    content_sources_reviewed: tuple[str, ...] = ()
    reviewer_summary: str = Field(min_length=10, max_length=600)
