"""Email Marketing Agent package."""

from marketpilot.agents.email_marketing.agent import EmailMarketingAgent
from marketpilot.agents.email_marketing.schemas import (
    EmailMarketingInput,
    EmailSequencePlan,
    EmailSequenceType,
    EmailStepDraft,
    EmailVariant,
    SimulatedEmailPayload,
)

__all__ = [
    "EmailMarketingAgent",
    "EmailMarketingInput",
    "EmailSequencePlan",
    "EmailSequenceType",
    "EmailStepDraft",
    "EmailVariant",
    "SimulatedEmailPayload",
]
