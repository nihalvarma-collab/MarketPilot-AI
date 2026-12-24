"""Workflow B (SEO & Content Strategy) mock fixtures for BrewNest Coffee.

Note: These are Demo Mode fixtures only. Per the approved Phase 1 roadmap,
the SEO & Keyword Agent itself is NOT implemented here (planned for Phase 8A).
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import CampaignRequest
from marketpilot.llm.mock_provider import FixtureKey, FixtureValue

BREWNEST_SEO_SEED_KEY = "brewnest-seo-home-brewing-90d"


class SeoKeywordCluster(BaseModel):
    """Fixture schema validating a single fictional keyword cluster."""

    model_config = ConfigDict(frozen=True)

    cluster_name: str = Field(min_length=3, max_length=120)
    search_intent: Literal["informational", "commercial", "transactional"]
    primary_keyword: str = Field(min_length=2, max_length=120)
    secondary_keywords: tuple[str, ...] = Field(min_length=1)
    simulated_monthly_volume: int = Field(ge=0)
    target_page_title: str = Field(min_length=5, max_length=120)
    meta_description: str = Field(min_length=10, max_length=200)


class WorkflowBSeoKeywordFixture(BaseModel):
    """Validated Workflow B SEO fixture payload (strictly simulated data)."""

    model_config = ConfigDict(frozen=True)

    pillar_topic: str = Field(min_length=5, max_length=160)
    clusters: tuple[SeoKeywordCluster, ...] = Field(min_length=2)
    internal_link_notes: tuple[str, ...] = Field(min_length=1)
    data_origin: Literal["simulated_demo"] = "simulated_demo"
    disclaimer: str = (
        "All search volumes and keyword clusters are fictional Demo Mode fixtures — "
        "not live SEO or Search Console data."
    )


def get_brewnest_seo_campaign_request() -> CampaignRequest:
    """Return the default 90-day Workflow B SEO strategy request for BrewNest Coffee."""
    return CampaignRequest(
        campaign_goal=(
            "Build a 90-day SEO and blog content strategy to grow organic traffic "
            "for BrewNest Coffee's home brewing guides."
        ),
        budget_usd=Decimal("3000.00"),
        duration_weeks=12,
        target_channels=("blog_seo", "email", "instagram"),
        target_audience_hint="Home brewers searching for simple cold-brew and pour-over guides",
        seed_key=BREWNEST_SEO_SEED_KEY,
    )


def get_brewnest_seo_keyword_fixture() -> WorkflowBSeoKeywordFixture:
    """Return the validated fictional SEO keyword cluster plan (fixture only)."""
    return WorkflowBSeoKeywordFixture(
        pillar_topic="Complete At-Home Cold Brew & Iced Coffee Guide",
        clusters=(
            SeoKeywordCluster(
                cluster_name="Cold Brew Basics",
                search_intent="informational",
                primary_keyword="how to make cold brew at home",
                secondary_keywords=(
                    "cold brew coffee ratio",
                    "how long to steep cold brew",
                    "coarse grind cold brew guide",
                ),
                simulated_monthly_volume=12000,
                target_page_title="How to Make Smooth Cold Brew at Home (Simple Ratio Guide)",
                meta_description=(
                    "Learn an easy overnight cold brew ratio, grind size, and storage tips "
                    "for smooth iced coffee at home."
                ),
            ),
            SeoKeywordCluster(
                cluster_name="Starter Kit Comparisons",
                search_intent="commercial",
                primary_keyword="best cold brew starter kit for beginners",
                secondary_keywords=(
                    "cold brew kit vs cafe iced coffee",
                    "home cold brew setup checklist",
                ),
                simulated_monthly_volume=2400,
                target_page_title="Beginner's Cold Brew Starter Kit Checklist (Simulated)",
                meta_description=(
                    "Compare home cold brew setups and see what tools help busy mornings "
                    "stay simple and consistent."
                ),
            ),
        ),
        internal_link_notes=(
            "Link both cluster guides back to the Cold Brew Basics pillar page.",
            "Include a soft CTA linking to the fictional Cold Brew Starter Kit page.",
        ),
    )


def create_brewnest_seo_mock_fixtures() -> dict[FixtureKey, FixtureValue]:
    """Return Workflow B mock fixtures compatible with the 3 active Phase 3 agents."""
    seo_fixture = get_brewnest_seo_keyword_fixture()
    return {
        ("market_research", "market_research_v1", BREWNEST_SEO_SEED_KEY): {
            "market_summary": (
                "[SIMULATED DEMO DATA] Fictional SEO scan shows remote-work home brewers "
                "frequently search beginner ratio guides before purchasing a starter kit."
            ),
            "key_trends": [
                "How-to brewing ratio articles attract repeat seasonal organic visits.",
                "Practical comparison guides bridge informational readers to starter kits.",
            ],
            "competitors": [
                {
                    "name": "BeanGuide Daily (fictional)",
                    "positioning": "Editorial coffee blog covering brewing fundamentals.",
                    "strength": "Broad library of beginner tutorials.",
                    "gap_opportunity": "Sparse actionable cold-brew meal-prep checklists.",
                }
            ],
            "opportunities": [
                "Publish one evergreen pillar guide paired with step-by-step cluster posts.",
                "Repurpose brewing checklists into newsletter onboarding series.",
            ],
            "swot_highlights": [
                "Strength: Approachable brand voice suits beginner searchers.",
                "Risk: Highly competitive head terms require focused long-tail clusters.",
            ],
            "confidence_note": (
                "Simulated Workflow B Demo Mode fixture — not live web or SEO data."
            ),
            "data_origin": "simulated_demo",
        },
        # Fixture payload stored under planned agent key (SEO agent itself is Phase 8A).
        ("seo_keyword", "seo_keyword_v1", BREWNEST_SEO_SEED_KEY): seo_fixture.model_dump(
            mode="json"
        ),
        ("campaign_strategy", "campaign_strategy_v1", BREWNEST_SEO_SEED_KEY): {
            "campaign_name": "BrewNest 90-Day Home Brewing SEO Plan (Simulated)",
            "objective": (
                "Grow organic discovery for BrewNest home brewing guides across 12 weeks "
                "with a simulated editorial budget of $3,000.00."
            ),
            "core_message": "Simple brewing guides that turn kitchen mornings into cafe moments.",
            "target_segment_summary": (
                "Beginner and intermediate home brewers seeking clear, fuss-free iced coffee steps."
            ),
            "channel_plan": [
                {
                    "channel": "blog_seo",
                    "share_percent": 65,
                    "allocated_budget_usd": "1950.00",
                    "rationale": "Funds pillar guide and supporting keyword cluster articles.",
                },
                {
                    "channel": "email",
                    "share_percent": 20,
                    "allocated_budget_usd": "600.00",
                    "rationale": "Distributes new brewing guides to opted-in readers.",
                },
                {
                    "channel": "instagram",
                    "share_percent": 15,
                    "allocated_budget_usd": "450.00",
                    "rationale": "Short visual snippets link readers back to full guides.",
                },
            ],
            "timeline_milestones": [
                "Weeks 1-4: Publish Cold Brew Basics pillar page and core ratio guide.",
                "Weeks 5-8: Launch Starter Kit checklist and comparison cluster posts.",
                "Weeks 9-12: Refresh internal links and review simulated organic metrics.",
            ],
            "kpis": [
                {
                    "metric": "Organic Guide Sessions (simulated)",
                    "target_value": "4,500 sessions / quarter",
                    "measurement_note": "Illustrative Demo Mode benchmark only.",
                },
                {
                    "metric": "Guide-to-Kit CTR (simulated)",
                    "target_value": "3.2%",
                    "measurement_note": "Simulated funnel engagement target.",
                },
            ],
            "success_criteria": (
                "Pillar and cluster outlines approved by human editor prior to simulated publish."
            ),
        },
        ("content_copywriting", "content_copywriting_v1", BREWNEST_SEO_SEED_KEY): {
            "campaign_name": "BrewNest 90-Day Home Brewing SEO Plan (Simulated)",
            "assets": [
                {
                    "asset_id": "bn_seo_pillar_01",
                    "asset_type": "seo_pillar_outline",
                    "channel": "blog_seo",
                    "headline": "How to Make Smooth Cold Brew at Home: A Simple Ratio Guide",
                    "body": (
                        "Outline: (1) Why cold brew tastes smoother, (2) 1:4 concentrate vs "
                        "1:8 ready-to-drink ratios, (3) Coarse grind & 12-16 hour steep chart, "
                        "(4) Fridge storage tips, (5) Soft CTA to Starter Kit checklist."
                    ),
                    "cta": "Download the Home Brewing Checklist",
                    "variant_label": "A",
                    "tone_notes": "Helpful, beginner-friendly editorial guide.",
                },
                {
                    "asset_id": "bn_seo_cluster_01",
                    "asset_type": "seo_cluster_brief",
                    "channel": "blog_seo",
                    "headline": "Cold Brew Starter Kit Checklist for Busy Mornings",
                    "body": (
                        "Brief: Compare jar + mesh filter, carafe brewer, and pre-portioned "
                        "packs with transparent cost-per-cup illustrations marked simulated."
                    ),
                    "cta": "Explore the Cold Brew Starter Kit",
                    "variant_label": "A",
                    "tone_notes": "Objective comparison without exaggerated claims.",
                },
            ],
            "brand_voice_notes": (
                "Clear, warm, educational tone aligned with BrewNest brand guidelines; "
                "contains zero prohibited claims."
            ),
        },
    }
