"""Unit tests for all 7 new specialized agents (Phases 8A, 8B, and 8C)."""

from decimal import Decimal

import pytest

from marketpilot.agents import (
    AnalyticsOptimizationAgent,
    AnalyticsOptimizationInput,
    AudiencePersonaAgent,
    AudiencePersonaInput,
    AudiencePersonaReport,
    BrandSafetyAgent,
    BrandSafetyReviewInput,
    CampaignStrategyBrief,
    ContentPackage,
    CopyAsset,
    CreativeDirectionAgent,
    CreativeDirectionInput,
    EmailMarketingAgent,
    EmailMarketingInput,
    MarketResearchReport,
    SeoKeywordAgent,
    SeoKeywordInput,
    SimulatedChannelMetric,
    SocialMediaAgent,
    SocialMediaInput,
)
from marketpilot.core.errors import (
    LLMInvalidResponseError,
    LLMProviderError,
    ValidationFailureError,
)
from marketpilot.demo import (
    BREWNEST_SEED_KEY,
    create_brewnest_mock_fixtures,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)
from marketpilot.llm import MockFailureMode, MockLLMProvider


def _base_fixtures() -> dict:
    return create_brewnest_mock_fixtures()


def _research_report() -> MarketResearchReport:
    raw = _base_fixtures()[("market_research", "market_research_v1", BREWNEST_SEED_KEY)]
    return MarketResearchReport.model_validate(raw)


def _strategy_brief() -> CampaignStrategyBrief:
    raw = _base_fixtures()[("campaign_strategy", "campaign_strategy_v1", BREWNEST_SEED_KEY)]
    return CampaignStrategyBrief.model_validate(raw)


def _content_package() -> ContentPackage:
    raw = _base_fixtures()[("content_copywriting", "content_copywriting_v1", BREWNEST_SEED_KEY)]
    return ContentPackage.model_validate(raw)


async def test_audience_persona_agent_success_and_rejects_mislabeled_origin() -> None:
    profile = get_brewnest_profile()
    req = get_default_brewnest_campaign_request()
    agent = AudiencePersonaAgent()

    ok_provider = MockLLMProvider(fixtures=_base_fixtures())
    output = await agent.run(
        AudiencePersonaInput(
            business_profile=profile,
            campaign_request=req,
            research_report=_research_report(),
        ),
        llm_provider=ok_provider,
        artifact_id="art_persona_1",
        seed_key=BREWNEST_SEED_KEY,
    )
    assert output.agent_id == "audience_persona"
    assert output.is_simulated is True
    assert output.requires_approval is False
    assert output.payload.data_origin == "simulated_demo"
    assert len(output.payload.personas) == 2

    bad_fixtures = _base_fixtures()
    tampered = dict(bad_fixtures[("audience_persona", "audience_persona_v1", BREWNEST_SEED_KEY)])
    tampered["data_origin"] = "live_research"
    bad_fixtures[("audience_persona", "audience_persona_v1", BREWNEST_SEED_KEY)] = tampered
    with pytest.raises(ValidationFailureError) as exc_info:
        await agent.run(
            AudiencePersonaInput(
                business_profile=profile,
                campaign_request=req,
                research_report=_research_report(),
            ),
            llm_provider=MockLLMProvider(fixtures=bad_fixtures),
            artifact_id="art_persona_bad",
            seed_key=BREWNEST_SEED_KEY,
        )
    assert exc_info.value.code == "MISLABELED_SIMULATED_DATA"


async def test_seo_keyword_agent_success_and_cluster_keyword_validation() -> None:
    profile = get_brewnest_profile()
    req = get_default_brewnest_campaign_request()
    agent = SeoKeywordAgent()
    persona = AudiencePersonaReport.model_validate(
        _base_fixtures()[("audience_persona", "audience_persona_v1", BREWNEST_SEED_KEY)]
    )

    output = await agent.run(
        SeoKeywordInput(
            business_profile=profile,
            campaign_request=req,
            research_report=_research_report(),
            audience_report=persona,
        ),
        llm_provider=MockLLMProvider(fixtures=_base_fixtures()),
        artifact_id="art_seo_1",
        seed_key=BREWNEST_SEED_KEY,
    )
    assert output.payload.data_origin == "simulated_demo"
    assert len(output.payload.keyword_clusters) == 2

    bad_fixtures = _base_fixtures()
    tampered = dict(bad_fixtures[("seo_keyword", "seo_keyword_v1", BREWNEST_SEED_KEY)])
    tampered["primary_keywords"] = ["unrelated keyword"]
    bad_fixtures[("seo_keyword", "seo_keyword_v1", BREWNEST_SEED_KEY)] = tampered
    with pytest.raises(ValidationFailureError) as exc_info:
        await agent.run(
            SeoKeywordInput(
                business_profile=profile,
                campaign_request=req,
                research_report=_research_report(),
            ),
            llm_provider=MockLLMProvider(fixtures=bad_fixtures),
            artifact_id="art_seo_bad",
            seed_key=BREWNEST_SEED_KEY,
        )
    assert exc_info.value.code == "INVALID_SEO_KEYWORD_PLAN"


async def test_creative_social_email_agents_require_approval_and_draft_only() -> None:
    profile = get_brewnest_profile()
    req = get_default_brewnest_campaign_request()
    strategy = _strategy_brief()
    copy_pkg = _content_package()
    provider = MockLLMProvider(fixtures=_base_fixtures())

    creative = await CreativeDirectionAgent().run(
        CreativeDirectionInput(
            business_profile=profile,
            campaign_request=req,
            strategy_brief=strategy,
            content_package=copy_pkg,
        ),
        llm_provider=provider,
        artifact_id="art_cr_1",
        seed_key=BREWNEST_SEED_KEY,
    )
    assert creative.requires_approval is True
    assert creative.payload.is_simulated is True
    assert len(creative.payload.concepts) == 2
    assert creative.risk_flags == ()

    social = await SocialMediaAgent().run(
        SocialMediaInput(
            business_profile=profile,
            campaign_request=req,
            strategy_brief=strategy,
            content_package=copy_pkg,
            creative_brief=creative.payload,
        ),
        llm_provider=provider,
        artifact_id="art_soc_1",
        seed_key=BREWNEST_SEED_KEY,
    )
    assert social.requires_approval is True
    assert social.payload.is_simulated is True
    assert all(
        p.tool_name == "sim_publish_social" for p in social.payload.simulated_action_payloads
    )
    assert social.risk_flags == ()

    email = await EmailMarketingAgent().run(
        EmailMarketingInput(
            business_profile=profile,
            campaign_request=req,
            strategy_brief=strategy,
            content_package=copy_pkg,
        ),
        llm_provider=provider,
        artifact_id="art_em_1",
        seed_key=BREWNEST_SEED_KEY,
    )
    assert email.requires_approval is True
    assert email.payload.is_simulated is True
    assert all(p.tool_name == "sim_send_email" for p in email.payload.simulated_action_payloads)
    assert email.risk_flags == ()


async def test_brand_safety_deterministic_block_cannot_be_overridden_by_llm() -> None:
    profile = get_brewnest_profile()
    req = get_default_brewnest_campaign_request()
    unsafe_copy = ContentPackage(
        campaign_name="Unsafe Draft",
        assets=(
            CopyAsset(
                asset_id="bad_01",
                asset_type="social_ad_copy",
                channel="instagram",
                headline="BrewNest cures fatigue fast",
                body="Try our amazing coffee that guarantees energy all day long.",
                cta="Shop Now",
            ),
        ),
        brand_voice_notes="Contains prohibited claim for test verification.",
    )
    # Fixture returns decision='pass', simulating a compromised or hallucinating LLM.
    provider = MockLLMProvider(fixtures=_base_fixtures())
    output = await BrandSafetyAgent().run(
        BrandSafetyReviewInput(
            business_profile=profile,
            campaign_request=req,
            content_package=unsafe_copy,
        ),
        llm_provider=provider,
        artifact_id="art_bs_blocked",
        seed_key=BREWNEST_SEED_KEY,
    )
    assert output.payload.decision == "blocked"
    assert output.requires_approval is True
    assert any("cures fatigue" in flag for flag in output.payload.deterministic_risk_flags)
    assert any(f.severity == "critical" for f in output.payload.findings)
    assert "copy:bad_01" in output.payload.content_sources_reviewed
    assert "cannot override" in output.payload.reviewer_summary.lower()


async def test_analytics_optimization_agent_and_error_modes() -> None:
    profile = get_brewnest_profile()
    req = get_default_brewnest_campaign_request()
    agent = AnalyticsOptimizationAgent()
    metrics = (
        SimulatedChannelMetric(
            channel="instagram",
            impressions=24000,
            clicks=720,
            conversions=46,
            spend_usd=Decimal("200.00"),
            revenue_usd=Decimal("1840.00"),
            data_origin="simulated_demo",
        ),
    )

    output = await agent.run(
        AnalyticsOptimizationInput(
            business_profile=profile,
            campaign_request=req,
            strategy_brief=_strategy_brief(),
            simulated_metrics=metrics,
        ),
        llm_provider=MockLLMProvider(fixtures=_base_fixtures()),
        artifact_id="art_an_1",
        seed_key=BREWNEST_SEED_KEY,
    )
    assert output.payload.data_origin == "simulated_demo"
    assert output.is_simulated is True
    assert sum((c.spend_usd for c in output.payload.channel_performance), Decimal("0")) == Decimal(
        "500.00"
    )
    assert output.payload.underperforming_channels == ("paid_search_sim",)

    # Missing fixture triggers non-retryable MOCK_FIXTURE_NOT_FOUND
    with pytest.raises(LLMProviderError) as exc_missing:
        await agent.run(
            AnalyticsOptimizationInput(business_profile=profile, campaign_request=req),
            llm_provider=MockLLMProvider(),
            artifact_id="art_an_miss",
            seed_key="missing-key",
        )
    assert exc_missing.value.code == "MOCK_FIXTURE_NOT_FOUND"
    assert exc_missing.value.retryable is False

    # Invalid JSON triggers retryable LLMInvalidResponseError
    bad_provider = MockLLMProvider(fixtures=_base_fixtures())
    bad_provider.queue_failure(
        ("analytics_optimization", "analytics_optimization_v1", BREWNEST_SEED_KEY),
        MockFailureMode.INVALID_JSON,
    )
    with pytest.raises(LLMInvalidResponseError):
        await agent.run(
            AnalyticsOptimizationInput(business_profile=profile, campaign_request=req),
            llm_provider=bad_provider,
            artifact_id="art_an_invalid",
            seed_key=BREWNEST_SEED_KEY,
        )

    # Mislabeled data_origin rejected
    bad_fixtures = _base_fixtures()
    tampered = dict(
        bad_fixtures[("analytics_optimization", "analytics_optimization_v1", BREWNEST_SEED_KEY)]
    )
    tampered["data_origin"] = "live_analytics"
    an_key = ("analytics_optimization", "analytics_optimization_v1", BREWNEST_SEED_KEY)
    bad_fixtures[an_key] = tampered
    with pytest.raises(ValidationFailureError) as exc_origin:
        await agent.run(
            AnalyticsOptimizationInput(business_profile=profile, campaign_request=req),
            llm_provider=MockLLMProvider(fixtures=bad_fixtures),
            artifact_id="art_an_origin",
            seed_key=BREWNEST_SEED_KEY,
        )
    assert exc_origin.value.code == "MISLABELED_SIMULATED_DATA"
