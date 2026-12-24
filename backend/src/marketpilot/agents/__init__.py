"""Specialized MarketPilot AI agents (Phase 3 initial trio)."""

from marketpilot.agents.base import (
    AgentOutput,
    BaseAgent,
    BusinessProfileInput,
    CampaignRequest,
)
from marketpilot.agents.campaign_strategy import (
    CampaignStrategyAgent,
    CampaignStrategyBrief,
    CampaignStrategyInput,
)
from marketpilot.agents.content_copywriting import (
    ContentCopywritingAgent,
    ContentCopywritingInput,
    ContentPackage,
    CopyAsset,
)
from marketpilot.agents.market_research import (
    CompetitorSnapshot,
    MarketResearchAgent,
    MarketResearchInput,
    MarketResearchReport,
)

__all__ = [
    "AgentOutput",
    "BaseAgent",
    "BusinessProfileInput",
    "CampaignRequest",
    "CampaignStrategyAgent",
    "CampaignStrategyBrief",
    "CampaignStrategyInput",
    "CompetitorSnapshot",
    "ContentCopywritingAgent",
    "ContentCopywritingInput",
    "ContentPackage",
    "CopyAsset",
    "MarketResearchAgent",
    "MarketResearchInput",
    "MarketResearchReport",
]
