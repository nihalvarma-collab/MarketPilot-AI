"""Unit tests for the central AgentRegistry (10 active, 0 planned)."""

import pytest

from marketpilot.agents import (
    AgentMetadata,
    AgentRegistry,
    MarketResearchAgent,
    build_default_registry,
)
from marketpilot.core.errors import ConfigurationError, NotFoundError


def test_default_registry_has_10_active_and_0_planned_agents() -> None:
    registry = build_default_registry()
    assert len(registry.list_all()) == 10
    assert {m.agent_id for m in registry.list_active()} == {
        "market_research",
        "audience_persona",
        "seo_keyword",
        "campaign_strategy",
        "content_copywriting",
        "creative_direction",
        "social_media",
        "email_marketing",
        "brand_safety",
        "analytics_optimization",
    }
    assert len(registry.list_planned()) == 0
    for agent_id in (
        "market_research",
        "audience_persona",
        "seo_keyword",
        "campaign_strategy",
        "content_copywriting",
        "creative_direction",
        "social_media",
        "email_marketing",
        "brand_safety",
        "analytics_optimization",
    ):
        assert registry.get_agent(agent_id).agent_id == agent_id

    assert registry.is_tool_allowed("market_research", "read_demo_fixtures") is True
    assert registry.is_tool_allowed("social_media", "sim_publish_social") is True
    assert registry.is_tool_allowed("email_marketing", "sim_send_email") is True
    assert registry.is_tool_allowed("brand_safety", "brand_safety_check") is True
    assert registry.is_tool_allowed("analytics_optimization", "sim_record_analytics") is True
    assert registry.is_tool_allowed("market_research", "sim_send_email") is False
    assert registry.is_tool_allowed("social_media", "real_publish_social") is False
    assert registry.is_tool_allowed("ghost_agent", "read_demo_fixtures") is False

    # Approval-required policy invariants preserved.
    assert registry.get_metadata("content_copywriting").requires_approval_for_outputs is True
    assert registry.get_metadata("social_media").requires_approval_for_outputs is True
    assert registry.get_metadata("email_marketing").requires_approval_for_outputs is True
    assert registry.get_metadata("creative_direction").requires_approval_for_outputs is True


def test_registry_errors_for_planned_unknown_duplicate_and_invalid_entries() -> None:
    registry = build_default_registry()
    with pytest.raises(NotFoundError, match="Unknown agent"):
        registry.get_metadata("does_not_exist")

    custom = AgentRegistry()
    custom.register(
        AgentMetadata(
            agent_id="future_agent",
            display_name="Future",
            status="planned",
            phase_note="Future phase",
        )
    )
    with pytest.raises(ConfigurationError, match="planned"):
        custom.get_agent("future_agent")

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
