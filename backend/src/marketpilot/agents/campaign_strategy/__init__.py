"""Campaign Strategy Agent package."""

from marketpilot.agents.campaign_strategy.agent import CampaignStrategyAgent
from marketpilot.agents.campaign_strategy.schemas import (
    CampaignStrategyBrief,
    CampaignStrategyInput,
    ChannelAllocation,
    KpiTarget,
)

__all__ = [
    "CampaignStrategyAgent",
    "CampaignStrategyBrief",
    "CampaignStrategyInput",
    "ChannelAllocation",
    "KpiTarget",
]
