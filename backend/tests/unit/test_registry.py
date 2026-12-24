"""Unit tests for the central AgentRegistry."""

import pytest

from marketpilot.agents import (
    AgentMetadata,
    AgentRegistry,
    MarketResearchAgent,
    build_default_registry,
)
from marketpilot.core.errors import ConfigurationError, NotFoundError


def test_default_registry_tracks_3_active_and_7_planned_agents() -> None:
    registry = build_default_registry()
    assert len(registry.list_all()) == 10
    assert {m.agent_id for m in registry.list_active()} == {
        "market_research",
        "campaign_strategy",
        "content_copywriting",
    }
    assert len(registry.list_planned()) == 7
    assert registry.get_agent("market_research").agent_id == "market_research"
    assert registry.is_tool_allowed("market_research", "read_demo_fixtures") is True
    assert registry.is_tool_allowed("market_research", "sim_send_email") is False
    assert registry.is_tool_allowed("ghost_agent", "read_demo_fixtures") is False


def test_registry_errors_for_planned_unknown_duplicate_and_invalid_entries() -> None:
    registry = build_default_registry()
    with pytest.raises(ConfigurationError, match="planned"):
        registry.get_agent("seo_keyword")
    with pytest.raises(NotFoundError, match="Unknown agent"):
        registry.get_metadata("does_not_exist")

    custom = AgentRegistry()
    with pytest.raises(ConfigurationError, match="live implementation"):
        custom.register(
            AgentMetadata(agent_id="market_research", display_name="MR", status="active")
        )
    with pytest.raises(ConfigurationError, match="does not match"):
        custom.register(
            AgentMetadata(agent_id="wrong_id", display_name="MR", status="active"),
            agent=MarketResearchAgent(),
        )
    custom.register(
        AgentMetadata(agent_id="market_research", display_name="MR", status="active"),
        agent=MarketResearchAgent(),
    )
    with pytest.raises(ConfigurationError, match="already registered"):
        custom.register(
            AgentMetadata(agent_id="market_research", display_name="MR Dup", status="active"),
            agent=MarketResearchAgent(),
        )
