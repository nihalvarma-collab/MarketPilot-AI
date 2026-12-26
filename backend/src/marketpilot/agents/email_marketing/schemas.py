"""Structured input/output schemas for the Email Marketing Agent."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.audience_persona.schemas import AudiencePersonaReport
from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief
from marketpilot.agents.content_copywriting.schemas import ContentPackage

EmailSequenceType = Literal["welcome", "product_launch", "promotional", "reminder"]


class EmailMarketingInput(BaseModel):
    """Structured context for drafting segmented email sequences."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    strategy_brief: CampaignStrategyBrief
    content_package: ContentPackage | None = None
    audience_report: AudiencePersonaReport | None = None


class EmailVariant(BaseModel):
    """Subject/preview A/B test variant for a draft email step."""

    model_config = ConfigDict(frozen=True)

    variant_label: str = Field(min_length=1, max_length=16)
    subject_line: str = Field(min_length=3, max_length=160)
    preview_text: str = Field(min_length=5, max_length=200)
    cta: str = Field(min_length=2, max_length=120)


class EmailStepDraft(BaseModel):
    """Single email draft requiring human approval before simulated send."""

    model_config = ConfigDict(frozen=True)

    email_id: str = Field(min_length=2, max_length=64)
    sequence_type: EmailSequenceType
    audience_segment: str = Field(min_length=2, max_length=120)
    subject_line: str = Field(min_length=3, max_length=160)
    preview_text: str = Field(min_length=5, max_length=200)
    email_body: str = Field(min_length=10, max_length=4000)
    cta: str = Field(min_length=2, max_length=120)
    send_day_offset: int = Field(ge=0, le=365)
    variants: tuple[EmailVariant, ...] = ()
    requires_approval: bool = True


class SimulatedEmailPayload(BaseModel):
    """Draft simulated payload queued only for future approved ToolPolicyEngine execution."""

    model_config = ConfigDict(frozen=True)

    tool_name: Literal["sim_send_email"] = "sim_send_email"
    action_type: Literal["email_send"] = "email_send"
    email_id: str = Field(min_length=2, max_length=64)
    audience_segment: str = Field(min_length=2, max_length=120)
    subject_line: str = Field(min_length=3, max_length=160)
    preview_text: str = Field(min_length=5, max_length=200)
    is_simulated: Literal[True] = True


class EmailSequencePlan(BaseModel):
    """Validated email sequence plan and draft simulated send payloads."""

    model_config = ConfigDict(frozen=True)

    email_sequences: tuple[EmailStepDraft, ...] = Field(min_length=1)
    audience_segments: tuple[str, ...] = Field(min_length=1)
    subject_lines: tuple[str, ...] = Field(min_length=1)
    preview_text: tuple[str, ...] = Field(min_length=1)
    email_body: tuple[str, ...] = Field(min_length=1)
    variants: tuple[EmailVariant, ...] = ()
    send_cadence: tuple[str, ...] = Field(min_length=1)
    simulated_action_payloads: tuple[SimulatedEmailPayload, ...] = Field(min_length=1)
    is_simulated: bool = True
