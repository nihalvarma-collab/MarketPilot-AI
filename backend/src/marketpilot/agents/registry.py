"""Central registry of all 10 MarketPilot AI agents (10 active, 0 planned)."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.analytics_optimization import AnalyticsOptimizationAgent
from marketpilot.agents.audience_persona import AudiencePersonaAgent
from marketpilot.agents.base import BaseAgent
from marketpilot.agents.brand_safety import BrandSafetyAgent
from marketpilot.agents.campaign_strategy import CampaignStrategyAgent
from marketpilot.agents.content_copywriting import ContentCopywritingAgent
from marketpilot.agents.creative_direction import CreativeDirectionAgent
from marketpilot.agents.email_marketing import EmailMarketingAgent
from marketpilot.agents.market_research import MarketResearchAgent
from marketpilot.agents.seo_keyword import SeoKeywordAgent
from marketpilot.agents.social_media import SocialMediaAgent
from marketpilot.core.errors import ConfigurationError, NotFoundError

AgentStatus = Literal["active", "planned"]


class AgentMetadata(BaseModel):
    """Declarative metadata and tool allow-list for a specialized agent."""

    model_config = ConfigDict(frozen=True)

    agent_id: str = Field(min_length=2, max_length=64)
    display_name: str = Field(min_length=2, max_length=120)
    version: str = Field(default="1.0.0", min_length=1, max_length=32)
    status: AgentStatus
    allowed_tools: tuple[str, ...] = ()
    requires_approval_for_outputs: bool = False
    phase_note: str = ""


class AgentRegistry:
    """Single source of truth for agent lookup, lifecycle status, and tool allow-lists."""

    def __init__(self) -> None:
        self._metadata: dict[str, AgentMetadata] = {}
        self._agents: dict[str, BaseAgent[Any, Any]] = {}

    def register(
        self,
        metadata: AgentMetadata,
        agent: BaseAgent[Any, Any] | None = None,
    ) -> None:
        """Register an agent's metadata and optional live implementation."""
        if metadata.agent_id in self._metadata:
            raise ConfigurationError(
                f"Agent '{metadata.agent_id}' is already registered.",
                code="DUPLICATE_AGENT_REGISTRATION",
            )
        if metadata.status == "active" and agent is None:
            raise ConfigurationError(
                f"Active agent '{metadata.agent_id}' requires a live implementation instance.",
                code="MISSING_AGENT_IMPLEMENTATION",
            )
        if agent is not None and agent.agent_id != metadata.agent_id:
            raise ConfigurationError(
                f"Agent instance id '{agent.agent_id}' does not match metadata "
                f"id '{metadata.agent_id}'.",
                code="AGENT_ID_MISMATCH",
            )
        self._metadata[metadata.agent_id] = metadata
        if agent is not None:
            self._agents[metadata.agent_id] = agent

    def has_agent(self, agent_id: str) -> bool:
        return agent_id in self._metadata

    def get_metadata(self, agent_id: str) -> AgentMetadata:
        metadata = self._metadata.get(agent_id)
        if metadata is None:
            raise NotFoundError(
                f"Unknown agent '{agent_id}'.",
                code="UNKNOWN_AGENT",
                details={"agent_id": agent_id},
            )
        return metadata

    def get_agent(self, agent_id: str) -> BaseAgent[Any, Any]:
        """Return the live implementation for an active agent."""
        metadata = self.get_metadata(agent_id)
        if metadata.status != "active":
            raise ConfigurationError(
                f"Agent '{agent_id}' is planned ({metadata.phase_note}) "
                "and not yet implemented.",
                code="AGENT_NOT_IMPLEMENTED",
                details={"agent_id": agent_id, "status": metadata.status},
            )
        return self._agents[agent_id]

    def list_all(self) -> tuple[AgentMetadata, ...]:
        return tuple(self._metadata.values())

    def list_active(self) -> tuple[AgentMetadata, ...]:
        return tuple(m for m in self._metadata.values() if m.status == "active")

    def list_planned(self) -> tuple[AgentMetadata, ...]:
        return tuple(m for m in self._metadata.values() if m.status == "planned")

    def is_tool_allowed(self, agent_id: str, tool_name: str) -> bool:
        """Return True only when the agent exists and explicitly lists the tool."""
        metadata = self._metadata.get(agent_id)
        if metadata is None:
            return False
        return tool_name in metadata.allowed_tools


def build_default_registry(
    *,
    market_research_agent: BaseAgent[Any, Any] | None = None,
    audience_persona_agent: BaseAgent[Any, Any] | None = None,
    seo_keyword_agent: BaseAgent[Any, Any] | None = None,
    campaign_strategy_agent: BaseAgent[Any, Any] | None = None,
    content_copywriting_agent: BaseAgent[Any, Any] | None = None,
    creative_direction_agent: BaseAgent[Any, Any] | None = None,
    social_media_agent: BaseAgent[Any, Any] | None = None,
    email_marketing_agent: BaseAgent[Any, Any] | None = None,
    brand_safety_agent: BaseAgent[Any, Any] | None = None,
    analytics_optimization_agent: BaseAgent[Any, Any] | None = None,
) -> AgentRegistry:
    """Create the default registry with all 10 active MarketPilot AI agents."""
    registry = AgentRegistry()

    registry.register(
        AgentMetadata(
            agent_id="market_research",
            display_name="Market Research",
            status="active",
            allowed_tools=("read_demo_fixtures",),
            requires_approval_for_outputs=False,
            phase_note="Active (Mock/Demo Mode)",
        ),
        agent=market_research_agent or MarketResearchAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="campaign_strategy",
            display_name="Campaign Strategy",
            status="active",
            allowed_tools=("budget_calculator",),
            requires_approval_for_outputs=False,
            phase_note="Active (Mock/Demo Mode)",
        ),
        agent=campaign_strategy_agent or CampaignStrategyAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="content_copywriting",
            display_name="Content & Copywriting",
            status="active",
            allowed_tools=("brand_safety_check", "sim_record_draft"),
            requires_approval_for_outputs=True,
            phase_note="Active (Mock/Demo Mode)",
        ),
        agent=content_copywriting_agent or ContentCopywritingAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="audience_persona",
            display_name="Audience & Persona",
            status="active",
            allowed_tools=(),
            requires_approval_for_outputs=False,
            phase_note="Phase 8A active (Mock/Demo Mode)",
        ),
        agent=audience_persona_agent or AudiencePersonaAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="seo_keyword",
            display_name="SEO & Keyword",
            status="active",
            allowed_tools=("read_demo_fixtures",),
            requires_approval_for_outputs=False,
            phase_note="Phase 8A active (Mock/Demo Mode)",
        ),
        agent=seo_keyword_agent or SeoKeywordAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="social_media",
            display_name="Social Media",
            status="active",
            allowed_tools=("sim_publish_social",),
            requires_approval_for_outputs=True,
            phase_note="Phase 8B active (Mock/Demo Mode — drafts only)",
        ),
        agent=social_media_agent or SocialMediaAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="email_marketing",
            display_name="Email Marketing",
            status="active",
            allowed_tools=("sim_send_email",),
            requires_approval_for_outputs=True,
            phase_note="Phase 8B active (Mock/Demo Mode — drafts only)",
        ),
        agent=email_marketing_agent or EmailMarketingAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="creative_direction",
            display_name="Creative Direction",
            status="active",
            allowed_tools=(),
            requires_approval_for_outputs=True,
            phase_note="Phase 8B active (Mock/Demo Mode — text briefs only)",
        ),
        agent=creative_direction_agent or CreativeDirectionAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="analytics_optimization",
            display_name="Analytics & Optimization",
            status="active",
            allowed_tools=("sim_record_analytics",),
            requires_approval_for_outputs=False,
            phase_note="Phase 8C active (Mock/Demo Mode — simulated metrics)",
        ),
        agent=analytics_optimization_agent or AnalyticsOptimizationAgent(),
    )
    registry.register(
        AgentMetadata(
            agent_id="brand_safety",
            display_name="Brand Safety & Compliance",
            status="active",
            allowed_tools=("brand_safety_check",),
            requires_approval_for_outputs=False,
            phase_note="Phase 8C active (deterministic non-overridable checks)",
        ),
        agent=brand_safety_agent or BrandSafetyAgent(),
    )

    return registry
