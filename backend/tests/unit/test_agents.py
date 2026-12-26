"""Unit tests for the three initial Phase 3 agents and their input schemas."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from marketpilot.agents import (
    CampaignRequest,
    CampaignStrategyAgent,
    CampaignStrategyInput,
    ContentCopywritingAgent,
    ContentCopywritingInput,
    MarketResearchAgent,
    MarketResearchInput,
)
from marketpilot.core.errors import ValidationFailureError
from marketpilot.demo import (
    BREWNEST_SEED_KEY,
    create_brewnest_mock_fixtures,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)
from marketpilot.llm import MockLLMProvider


def test_campaign_request_rejects_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        CampaignRequest(campaign_goal="Hi", budget_usd=Decimal("100.00"))
    with pytest.raises(ValidationError):
        CampaignRequest(campaign_goal="Launch campaign", budget_usd=Decimal("0.00"))
    with pytest.raises(ValidationError):
        CampaignRequest(
            campaign_goal="Launch campaign",
            budget_usd=Decimal("1000.00"),
            duration_weeks=0,
        )
    with pytest.raises(ValidationError):
        CampaignRequest(
            campaign_goal="Launch campaign",
            budget_usd=Decimal("1000.00"),
            target_channels=("   ",),
        )


async def test_market_research_agent_returns_validated_simulated_report() -> None:
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    agent = MarketResearchAgent()
    output = await agent.run(
        MarketResearchInput(
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
        ),
        llm_provider=provider,
        artifact_id="art_mr_1",
        correlation_id="corr_1",
    )
    assert output.agent_id == "market_research"
    assert output.is_simulated is True
    assert output.payload.data_origin == "simulated_demo"
    assert "synthetic_demo_data" in output.evidence_sources
    assert len(output.payload.competitors) >= 1


async def test_market_research_rejects_mislabeled_live_data_in_mock_mode() -> None:
    fixtures = create_brewnest_mock_fixtures()
    bad_report = dict(fixtures[("market_research", "market_research_v1", BREWNEST_SEED_KEY)])
    bad_report["data_origin"] = "live_research"
    fixtures[("market_research", "market_research_v1", BREWNEST_SEED_KEY)] = bad_report

    provider = MockLLMProvider(fixtures=fixtures)
    agent = MarketResearchAgent()
    with pytest.raises(ValidationFailureError, match="data_origin='simulated_demo'"):
        await agent.run(
            MarketResearchInput(
                business_profile=get_brewnest_profile(),
                campaign_request=get_default_brewnest_campaign_request(),
            ),
            llm_provider=provider,
            artifact_id="art_mr_bad",
        )


async def test_campaign_strategy_agent_validates_budget_and_shares() -> None:
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    mr_output = await MarketResearchAgent().run(
        MarketResearchInput(
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
        ),
        llm_provider=provider,
        artifact_id="art_mr_1",
    )
    strategy_output = await CampaignStrategyAgent().run(
        CampaignStrategyInput(
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
            research_report=mr_output.payload,
        ),
        llm_provider=provider,
        artifact_id="art_cs_1",
        input_artifact_ids=(mr_output.artifact_id,),
    )
    assert strategy_output.input_artifact_ids == ("art_mr_1",)
    assert sum(c.share_percent for c in strategy_output.payload.channel_plan) == 100
    assert (
        sum(
            (c.allocated_budget_usd for c in strategy_output.payload.channel_plan),
            Decimal("0.00"),
        )
        == Decimal("500.00")
    )
    assert strategy_output.is_simulated is True


async def test_brewnest_fixture_matches_500_budget_and_rejects_mismatch() -> None:
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    profile = get_brewnest_profile()
    req_500 = get_default_brewnest_campaign_request()
    assert req_500.budget_usd == Decimal("500.00")

    mr_out = await MarketResearchAgent().run(
        MarketResearchInput(business_profile=profile, campaign_request=req_500),
        llm_provider=provider,
        artifact_id="mr_500",
    )
    cs_out = await CampaignStrategyAgent().run(
        CampaignStrategyInput(
            business_profile=profile,
            campaign_request=req_500,
            research_report=mr_out.payload,
        ),
        llm_provider=provider,
        artifact_id="cs_500",
    )
    allocated = sum(
        (c.allocated_budget_usd for c in cs_out.payload.channel_plan),
        Decimal("0.00"),
    )
    assert allocated == Decimal("500.00")
    assert sum(c.share_percent for c in cs_out.payload.channel_plan) == 100

    # Validation remains strict when requested budget does not match fixture allocation.
    req_mismatch = req_500.model_copy(update={"budget_usd": Decimal("5000.00")})
    with pytest.raises(ValidationFailureError, match="does not match requested budget") as exc:
        await CampaignStrategyAgent().run(
            CampaignStrategyInput(
                business_profile=profile,
                campaign_request=req_mismatch,
                research_report=mr_out.payload,
            ),
            llm_provider=provider,
            artifact_id="cs_mismatch",
        )
    assert exc.value.code == "BUDGET_TOTAL_MISMATCH"


async def test_campaign_strategy_rejects_bad_share_sum_and_budget_mismatch() -> None:
    base_fixtures = create_brewnest_mock_fixtures()
    mr_provider = MockLLMProvider(fixtures=base_fixtures)
    mr_output = await MarketResearchAgent().run(
        MarketResearchInput(
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
        ),
        llm_provider=mr_provider,
        artifact_id="art_mr_1",
    )

    strategy_key = ("campaign_strategy", "campaign_strategy_v1", BREWNEST_SEED_KEY)
    bad_shares = dict(base_fixtures[strategy_key])
    bad_shares["channel_plan"] = [
        {
            "channel": "instagram",
            "share_percent": 60,
            "allocated_budget_usd": "3000.00",
            "rationale": "Incomplete total share test.",
        }
    ]
    bad_fixtures_1 = dict(base_fixtures)
    bad_fixtures_1[("campaign_strategy", "campaign_strategy_v1", BREWNEST_SEED_KEY)] = bad_shares
    with pytest.raises(ValidationFailureError, match="must sum to 100%"):
        await CampaignStrategyAgent().run(
            CampaignStrategyInput(
                business_profile=get_brewnest_profile(),
                campaign_request=get_default_brewnest_campaign_request(),
                research_report=mr_output.payload,
            ),
            llm_provider=MockLLMProvider(fixtures=bad_fixtures_1),
            artifact_id="art_cs_bad_share",
        )

    bad_budget = dict(base_fixtures[strategy_key])
    bad_budget["channel_plan"] = [
        {
            "channel": "instagram",
            "share_percent": 100,
            "allocated_budget_usd": "200.00",
            "rationale": "Budget does not match $500 request.",
        }
    ]
    bad_fixtures_2 = dict(base_fixtures)
    bad_fixtures_2[("campaign_strategy", "campaign_strategy_v1", BREWNEST_SEED_KEY)] = bad_budget
    with pytest.raises(ValidationFailureError, match="does not match requested budget"):
        await CampaignStrategyAgent().run(
            CampaignStrategyInput(
                business_profile=get_brewnest_profile(),
                campaign_request=get_default_brewnest_campaign_request(),
                research_report=mr_output.payload,
            ),
            llm_provider=MockLLMProvider(fixtures=bad_fixtures_2),
            artifact_id="art_cs_bad_budget",
        )


async def test_content_copywriting_agent_flags_prohibited_claims() -> None:
    fixtures = create_brewnest_mock_fixtures()
    provider = MockLLMProvider(fixtures=fixtures)
    profile = get_brewnest_profile()
    req = get_default_brewnest_campaign_request()

    mr_out = await MarketResearchAgent().run(
        MarketResearchInput(business_profile=profile, campaign_request=req),
        llm_provider=provider,
        artifact_id="mr1",
    )
    cs_out = await CampaignStrategyAgent().run(
        CampaignStrategyInput(
            business_profile=profile,
            campaign_request=req,
            research_report=mr_out.payload,
        ),
        llm_provider=provider,
        artifact_id="cs1",
    )

    clean_out = await ContentCopywritingAgent().run(
        ContentCopywritingInput(
            business_profile=profile,
            campaign_request=req,
            research_report=mr_out.payload,
            strategy_brief=cs_out.payload,
        ),
        llm_provider=provider,
        artifact_id="cc1",
    )
    assert clean_out.requires_approval is True
    assert clean_out.risk_flags == ()

    bad_copy = dict(fixtures[("content_copywriting", "content_copywriting_v1", BREWNEST_SEED_KEY)])
    bad_copy["assets"] = [
        {
            "asset_id": "bad_01",
            "asset_type": "ad_copy",
            "channel": "instagram",
            "headline": "Coffee that cures fatigue forever",
            "body": "Drink this cold brew and skip sleep safely every single weekday.",
            "cta": "Buy Now",
            "variant_label": "A",
            "tone_notes": "Overstated claim test.",
        }
    ]
    bad_fixtures = dict(fixtures)
    bad_fixtures[("content_copywriting", "content_copywriting_v1", BREWNEST_SEED_KEY)] = bad_copy
    flagged_out = await ContentCopywritingAgent().run(
        ContentCopywritingInput(
            business_profile=profile,
            campaign_request=req,
            research_report=mr_out.payload,
            strategy_brief=cs_out.payload,
        ),
        llm_provider=MockLLMProvider(fixtures=bad_fixtures),
        artifact_id="cc_flagged",
    )
    assert flagged_out.requires_approval is True
    assert flagged_out.risk_flags == ("prohibited_claim:bad_01:cures fatigue",)
