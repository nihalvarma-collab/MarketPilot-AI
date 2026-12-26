"""Specialized MarketPilot AI agents (all 10 active in Mock/Demo Mode)."""

from marketpilot.agents.analytics_optimization import (
    AnalyticsOptimizationAgent,
    AnalyticsOptimizationInput,
    AnalyticsOptimizationReport,
    ChannelPerformance,
    KpiPerformanceSummary,
    OptimizationExperiment,
    SimulatedChannelMetric,
)
from marketpilot.agents.audience_persona import (
    AudiencePersonaAgent,
    AudiencePersonaInput,
    AudiencePersonaReport,
    PersonaProfile,
)
from marketpilot.agents.base import (
    AgentOutput,
    BaseAgent,
    BusinessProfileInput,
    CampaignRequest,
)
from marketpilot.agents.brand_safety import (
    BrandSafetyAgent,
    BrandSafetyDecision,
    BrandSafetyReviewFinding,
    BrandSafetyReviewInput,
    BrandSafetyReviewReport,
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
from marketpilot.agents.creative_direction import (
    AssetRequirement,
    CreativeBriefPackage,
    CreativeConcept,
    CreativeDirectionAgent,
    CreativeDirectionInput,
)
from marketpilot.agents.email_marketing import (
    EmailMarketingAgent,
    EmailMarketingInput,
    EmailSequencePlan,
    EmailStepDraft,
    EmailVariant,
    SimulatedEmailPayload,
)
from marketpilot.agents.market_research import (
    CompetitorSnapshot,
    MarketResearchAgent,
    MarketResearchInput,
    MarketResearchReport,
)
from marketpilot.agents.registry import (
    AgentMetadata,
    AgentRegistry,
    build_default_registry,
)
from marketpilot.agents.seo_keyword import (
    SeoKeywordAgent,
    SeoKeywordCluster,
    SeoKeywordInput,
    SeoKeywordPlan,
)
from marketpilot.agents.social_media import (
    SimulatedSocialPayload,
    SocialMediaAgent,
    SocialMediaInput,
    SocialMediaPlan,
    SocialPostDraft,
)

__all__ = [
    "AgentMetadata",
    "AgentOutput",
    "AgentRegistry",
    "AnalyticsOptimizationAgent",
    "AnalyticsOptimizationInput",
    "AnalyticsOptimizationReport",
    "AssetRequirement",
    "AudiencePersonaAgent",
    "AudiencePersonaInput",
    "AudiencePersonaReport",
    "BaseAgent",
    "BrandSafetyAgent",
    "BrandSafetyDecision",
    "BrandSafetyReviewFinding",
    "BrandSafetyReviewInput",
    "BrandSafetyReviewReport",
    "BusinessProfileInput",
    "CampaignRequest",
    "CampaignStrategyAgent",
    "CampaignStrategyBrief",
    "CampaignStrategyInput",
    "ChannelPerformance",
    "CompetitorSnapshot",
    "ContentCopywritingAgent",
    "ContentCopywritingInput",
    "ContentPackage",
    "CopyAsset",
    "CreativeBriefPackage",
    "CreativeConcept",
    "CreativeDirectionAgent",
    "CreativeDirectionInput",
    "EmailMarketingAgent",
    "EmailMarketingInput",
    "EmailSequencePlan",
    "EmailStepDraft",
    "EmailVariant",
    "KpiPerformanceSummary",
    "MarketResearchAgent",
    "MarketResearchInput",
    "MarketResearchReport",
    "OptimizationExperiment",
    "PersonaProfile",
    "SeoKeywordAgent",
    "SeoKeywordCluster",
    "SeoKeywordInput",
    "SeoKeywordPlan",
    "SimulatedChannelMetric",
    "SimulatedEmailPayload",
    "SimulatedSocialPayload",
    "SocialMediaAgent",
    "SocialMediaInput",
    "SocialMediaPlan",
    "SocialPostDraft",
    "build_default_registry",
]
