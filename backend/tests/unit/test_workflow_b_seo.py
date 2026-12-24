"""Tests validating Workflow B SEO mock fixtures without implementing an SEO agent."""

from decimal import Decimal

from marketpilot.agents import build_default_registry
from marketpilot.core.config import Settings
from marketpilot.demo import (
    BREWNEST_SEO_SEED_KEY,
    WorkflowBSeoKeywordFixture,
    create_brewnest_seo_mock_fixtures,
    create_demo_tenant_context,
    get_brewnest_profile,
    get_brewnest_seo_campaign_request,
    get_brewnest_seo_keyword_fixture,
)
from marketpilot.llm import MockLLMProvider
from marketpilot.orchestration import MasterOrchestrator, WorkflowInput, WorkflowStatus


def test_workflow_b_seo_fixture_validates_and_seo_agent_remains_planned() -> None:
    registry = build_default_registry()
    assert registry.get_metadata("seo_keyword").status == "planned"

    fixture = get_brewnest_seo_keyword_fixture()
    assert fixture.data_origin == "simulated_demo"
    assert len(fixture.clusters) >= 2
    assert "fictional" in fixture.disclaimer.lower()

    raw_map = create_brewnest_seo_mock_fixtures()
    seo_raw = raw_map[("seo_keyword", "seo_keyword_v1", BREWNEST_SEO_SEED_KEY)]
    validated = WorkflowBSeoKeywordFixture.model_validate(seo_raw)
    assert validated == fixture


async def test_workflow_b_fixtures_run_through_active_3_agent_orchestrator() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_seo_mock_fixtures())
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    result = await orchestrator.run(
        WorkflowInput(
            tenant_context=create_demo_tenant_context(),
            business_profile=get_brewnest_profile(),
            campaign_request=get_brewnest_seo_campaign_request(),
            correlation_id="corr_workflow_b_seo",
        )
    )
    assert result.status == WorkflowStatus.COMPLETED
    assert result.is_simulated is True
    assert result.risk_flags == ()
    assert result.strategy_brief is not None
    assert sum(c.share_percent for c in result.strategy_brief.channel_plan) == 100
    assert (
        sum((c.allocated_budget_usd for c in result.strategy_brief.channel_plan), Decimal("0"))
        == Decimal("3000.00")
    )
    assert result.content_package is not None
    assert len(result.content_package.assets) == 2
