"""Workflow B (SEO & Content Strategy) mock fixtures for BrewNest Coffee.

All search volumes, clusters, and metrics in this module are fictional Demo Mode
fixtures created strictly for offline testing and demonstration ($3,000.00 budget).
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
    """Return Workflow B mock fixtures for all 10 agents ($3,000.00 SEO budget)."""
    seo_fixture = get_brewnest_seo_keyword_fixture()
    seo_plan_payload = {
        "primary_keywords": [c.primary_keyword for c in seo_fixture.clusters],
        "secondary_keywords": [
            kw for c in seo_fixture.clusters for kw in c.secondary_keywords
        ],
        "keyword_clusters": [c.model_dump(mode="json") for c in seo_fixture.clusters],
        "search_intent": {c.primary_keyword: c.search_intent for c in seo_fixture.clusters},
        "pillar_topics": [seo_fixture.pillar_topic],
        "cluster_topics": [c.cluster_name for c in seo_fixture.clusters],
        "meta_titles": [c.target_page_title for c in seo_fixture.clusters],
        "meta_descriptions": [c.meta_description for c in seo_fixture.clusters],
        "internal_linking": list(seo_fixture.internal_link_notes),
        "data_origin": "simulated_demo",
        "disclaimer": seo_fixture.disclaimer,
    }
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
        ("audience_persona", "audience_persona_v1", BREWNEST_SEO_SEED_KEY): {
            "personas": [
                {
                    "persona_id": "bn_seo_persona_01",
                    "name": "Sam — Curious Home Brewer (fictional)",
                    "role_or_lifestyle": "Searches beginner brewing ratios before buying gear",
                    "demographics": "Age 25-40, coffee drinker exploring home cold brew",
                    "goals": ["Master a repeatable home cold brew ratio without bitter taste."],
                    "pain_points": ["Conflicting ratio advice across random blog posts."],
                    "buying_objections": ["Unsure if starter kit beats basic jar setup."],
                    "messaging_angles": ["Clear, tested step-by-step checklists."],
                    "preferred_channels": ["blog_seo", "email", "instagram"],
                    "campaign_fit_note": "High fit for evergreen pillar and cluster guides.",
                }
            ],
            "primary_segment": "Beginner home brewers searching for simple cold-brew guides.",
            "demographics": ["Ages 25-40 (simulated ICP)"],
            "customer_goals": ["Reliable homemade iced coffee without barista jargon."],
            "pain_points": ["Overwhelming brewing charts and inconsistent grind tips."],
            "buying_objections": ["Uncertain whether starter kits justify the upfront spend."],
            "messaging_angles": ["One clear guide from bean ratio to fridge storage."],
            "channel_preferences": ["blog_seo", "email", "instagram"],
            "data_origin": "simulated_demo",
        },
        ("seo_keyword", "seo_keyword_v1", BREWNEST_SEO_SEED_KEY): seo_plan_payload,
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
        ("creative_direction", "creative_direction_v1", BREWNEST_SEO_SEED_KEY): {
            "concepts": [
                {
                    "concept_id": "bn_seo_cr_01",
                    "title": "Cold Brew Ratio Card Series",
                    "channel": "blog_seo",
                    "visual_direction": "Clean editorial infographic showing 1:4 vs 1:8 ratios.",
                    "composition_note": "Modular cards reusable in blog embeds and Instagram.",
                    "image_prompt": (
                        "Clean minimalist editorial illustration of glass coffee carafe ratio "
                        "levels on warm cream backdrop, flat vector style, no text overlays."
                    ),
                }
            ],
            "creative_rationale": "Visual ratio aids lower friction for beginner readers.",
            "visual_guidelines": ["Maintain warm neutral cream and espresso accents."],
            "color_palette": ["#2C1E16 Espresso", "#F5EFE6 Cream", "#6E8898 Slate Blue"],
            "typography_guidance": ["Readable monospace ratios paired with crisp sans headers."],
            "image_prompts": ["Minimalist cold brew ratio infographic illustration, warm cream."],
            "composition_notes": ["Leave padding for blog captions and alt-text clarity."],
            "asset_requirements": [
                {
                    "asset_type": "blog_header_diagram",
                    "dimensions_or_ratio": "1200x630",
                    "channel": "blog_seo",
                    "notes": "Text brief only — no image generation executed.",
                }
            ],
            "is_simulated": True,
        },
        ("social_media", "social_media_v1", BREWNEST_SEO_SEED_KEY): {
            "platform": "instagram",
            "posts": [
                {
                    "post_id": "bn_seo_soc_01",
                    "platform": "instagram",
                    "content_type": "carousel_summary",
                    "caption": (
                        "Save this simple 1:4 concentrate vs 1:8 ready-to-pour cold brew guide "
                        "for your next weekend coffee batch."
                    ),
                    "hashtags": ["#ColdBrewGuide", "#HomeBrewing", "#BrewNestCoffee"],
                    "schedule_note": "Week 3 Wed 9:00 AM (draft schedule only).",
                    "cta": "Read the Full Ratio Guide",
                    "requires_approval": True,
                }
            ],
            "captions": ["Simple cold brew ratio carousel pointing to the pillar guide."],
            "hashtags": ["#ColdBrewGuide", "#HomeBrewing"],
            "content_type": "seo_amplification_post",
            "schedule_notes": ["Week 3: Amplify pillar article after editorial review."],
            "campaign_alignment": "Drives social readers back to the $3,000 SEO content hub.",
            "simulated_action_payloads": [
                {
                    "tool_name": "sim_publish_social",
                    "action_type": "social_post",
                    "post_id": "bn_seo_soc_01",
                    "platform": "instagram",
                    "caption": "Save this simple cold brew ratio guide for your next batch.",
                    "hashtags": ["#ColdBrewGuide", "#HomeBrewing"],
                    "is_simulated": True,
                }
            ],
            "is_simulated": True,
        },
        ("email_marketing", "email_marketing_v1", BREWNEST_SEO_SEED_KEY): {
            "email_sequences": [
                {
                    "email_id": "bn_seo_em_01",
                    "sequence_type": "promotional",
                    "audience_segment": "Home brewing newsletter subscribers",
                    "subject_line": "New guide: smooth cold brew ratios without guesswork",
                    "preview_text": "1:4 concentrate vs 1:8 ready-to-pour explained simply.",
                    "email_body": (
                        "Our new beginner brewing guide breaks down grind size, steep times, "
                        "and fridge storage in five easy minutes."
                    ),
                    "cta": "Read the Cold Brew Guide",
                    "send_day_offset": 0,
                    "variants": [],
                    "requires_approval": True,
                }
            ],
            "audience_segments": ["Home brewing newsletter subscribers"],
            "subject_lines": ["New guide: smooth cold brew ratios without guesswork"],
            "preview_text": ["1:4 concentrate vs 1:8 ready-to-pour explained simply."],
            "email_body": ["Editorial newsletter promoting the Cold Brew Basics pillar guide."],
            "variants": [],
            "send_cadence": ["Day 0: Pillar guide announcement"],
            "simulated_action_payloads": [
                {
                    "tool_name": "sim_send_email",
                    "action_type": "email_send",
                    "email_id": "bn_seo_em_01",
                    "audience_segment": "Home brewing newsletter subscribers",
                    "subject_line": "New guide: smooth cold brew ratios without guesswork",
                    "preview_text": "1:4 concentrate vs 1:8 ready-to-pour explained simply.",
                    "is_simulated": True,
                }
            ],
            "is_simulated": True,
        },
        ("brand_safety", "brand_safety_v1", BREWNEST_SEO_SEED_KEY): {
            "decision": "pass",
            "findings": [],
            "deterministic_risk_flags": [],
            "unsupported_claims": [],
            "content_sources_reviewed": [],
            "reviewer_summary": (
                "Simulated review confirms educational SEO drafts follow BrewNest voice; "
                "deterministic prohibited-claim check runs outside prompt."
            ),
        },
        ("analytics_optimization", "analytics_optimization_v1", BREWNEST_SEO_SEED_KEY): {
            "kpi_summaries": [
                {
                    "metric": "Organic Guide Sessions (simulated)",
                    "target_value": "4,500 sessions / quarter",
                    "actual_value": "4,120 sessions (simulated)",
                    "status": "on_track",
                    "note": "Simulated 90-day projection for editorial planning.",
                }
            ],
            "channel_performance": [
                {
                    "channel": "blog_seo",
                    "impressions": 42000,
                    "clicks": 4120,
                    "conversions": 132,
                    "ctr_percent": "9.81",
                    "conversion_rate_percent": "3.20",
                    "spend_usd": "1950.00",
                    "revenue_usd": "5280.00",
                    "roas": "2.71",
                    "status": "strong",
                },
                {
                    "channel": "email",
                    "impressions": 9000,
                    "clicks": 720,
                    "conversions": 44,
                    "ctr_percent": "8.00",
                    "conversion_rate_percent": "6.11",
                    "spend_usd": "600.00",
                    "revenue_usd": "1760.00",
                    "roas": "2.93",
                    "status": "strong",
                },
                {
                    "channel": "instagram",
                    "impressions": 16000,
                    "clicks": 480,
                    "conversions": 15,
                    "ctr_percent": "3.00",
                    "conversion_rate_percent": "3.13",
                    "spend_usd": "450.00",
                    "revenue_usd": "600.00",
                    "roas": "1.33",
                    "status": "underperforming",
                },
            ],
            "performance_insights": [
                "[SIMULATED DEMO DATA] Editorial spend sums to $3,000.00 "
                "(separate from $500 launch)."
            ],
            "underperforming_channels": ["instagram"],
            "optimization_recommendations": [
                "Expand internal links from ratio guide to Starter Kit checklist."
            ],
            "experiments": [
                {
                    "experiment_id": "bn_seo_exp_01",
                    "channel": "blog_seo",
                    "hypothesis": "Adding a quick ratio summary box improves guide-to-kit CTR.",
                    "metric_to_watch": "guide_to_kit_ctr",
                    "duration_days": 30,
                }
            ],
            "data_origin": "simulated_demo",
        },
    }
