"""Tests validating Workflow B SEO fixtures ($3,000) and active SEO agent integration."""

from decimal import Decimal

from marketpilot.agents import SeoKeywordPlan, build_default_registry
from marketpilot.core.config import Settings
from marketpilot.demo import (
    BREWNEST_SEED_KEY,
    BREWNEST_SEO_SEED_KEY,
    create_brewnest_mock_fixtures,
    create_brewnest_seo_mock_fixtures,
    create_demo_tenant_context,
    get_brewnest_profile,
    get_brewnest_seo_campaign_request,
    get_brewnest_seo_keyword_fixture,
    get_default_brewnest_campaign_request,
)
from marketpilot.llm import MockLLMProvider
from marketpilot.orchestration import (
    MasterOrchestrator,
    WorkflowInput,
    WorkflowIntent,
    WorkflowStatus,
)


def test_workflow_b_seo_fixture_validates_and_stays_separate_from_workflow_a() -> None:
    registry = build_default_registry()
    assert registry.get_metadata("seo_keyword").status == "active"

    assert BREWNEST_SEO_SEED_KEY != BREWNEST_SEED_KEY
    assert get_default_brewnest_campaign_request().budget_usd == Decimal("500.00")
    assert get_brewnest_seo_campaign_request().budget_usd == Decimal("3000.00")

    fixture = get_brewnest_seo_keyword_fixture()
    assert fixture.data_origin == "simulated_demo"
    assert len(fixture.clusters) >= 2
    assert "fictional" in fixture.disclaimer.lower()

    seo_map = create_brewnest_seo_mock_fixtures()
    wf_a_map = create_brewnest_mock_fixtures()
    assert set(seo_map.keys()).isdisjoint(set(wf_a_map.keys()))

    seo_raw = seo_map[("seo_keyword", "seo_keyword_v1", BREWNEST_SEO_SEED_KEY)]
    plan = SeoKeywordPlan.model_validate(seo_raw)
    assert plan.data_origin == "simulated_demo"
    assert len(plan.keyword_clusters) == 2


async def test_workflow_b_runs_full_seo_content_strategy_dag() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_seo_mock_fixtures())
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    result = await orchestrator.run(
        WorkflowInput(
            tenant_context=create_demo_tenant_context(),
            business_profile=get_brewnest_profile(),
            campaign_request=get_brewnest_seo_campaign_request(),
            correlation_id="corr_workflow_b_seo",
            workflow_intent=WorkflowIntent.SEO_CONTENT_STRATEGY,
        )
    )
    assert result.status == WorkflowStatus.COMPLETED
    assert result.is_simulated is True
    assert result.risk_flags == ()
    assert [step.node_name for step in result.execution_trace] == [
        "intake",
        "market_research",
        "audience_persona",
        "seo_keyword",
        "campaign_strategy",
        "content_copywriting",
        "brand_safety",
    ]
    assert result.audience_report is not None
    assert result.seo_plan is not None
    assert result.seo_plan.data_origin == "simulated_demo"
    assert result.strategy_brief is not None
    assert sum(c.share_percent for c in result.strategy_brief.channel_plan) == 100
    assert (
        sum((c.allocated_budget_usd for c in result.strategy_brief.channel_plan), Decimal("0"))
        == Decimal("3000.00")
    )
    assert result.content_package is not None
    assert len(result.content_package.assets) == 2
    assert result.brand_safety_report is not None
    assert result.brand_safety_report.decision == "pass"
