"""Deterministic fictional fixtures for BrewNest Coffee (Demo Mode only).

All trends, competitors, budgets, and copy in this module are synthetic
examples created strictly for offline testing and demonstration.
"""

from decimal import Decimal
from uuid import UUID

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.llm.mock_provider import FixtureKey, FixtureValue

BREWNEST_SEED_KEY = "brewnest-summer-cold-brew"

# Deterministic UUIDs so Demo Mode CLI output is reproducible across runs.
_DEMO_USER_ID = UUID("00000000-0000-0000-0000-000000000001")
_DEMO_ORG_ID = UUID("00000000-0000-0000-0000-000000000010")
_DEMO_WORKSPACE_ID = UUID("00000000-0000-0000-0000-000000000100")


def create_demo_tenant_context(*, role: Role = Role.MARKETER) -> TenantContext:
    """Return a deterministic Demo Mode TenantContext for BrewNest Coffee."""
    return TenantContext(
        user_id=_DEMO_USER_ID,
        organization_id=_DEMO_ORG_ID,
        workspace_id=_DEMO_WORKSPACE_ID,
        role=role,
        workspace_mode=WorkspaceMode.DEMO,
    )


def get_brewnest_profile() -> BusinessProfileInput:
    """Return the fictional BrewNest Coffee business profile."""
    return BusinessProfileInput(
        brand_name="BrewNest Coffee",
        industry="Specialty Coffee & DTC Subscriptions",
        tagline="Cafe-grade cold brew, zero morning rush.",
        products_services=(
            "Cold Brew Starter Kit",
            "Monthly Single-Origin Bean Subscription",
            "Concentrate Mini-Packs",
        ),
        target_markets=("Urban remote workers", "Busy young professionals"),
        brand_voice=("warm", "straightforward", "craft-focused", "unpretentious"),
        prohibited_claims=(
            "cures fatigue",
            "guaranteed weight loss",
            "100% medical grade",
        ),
        is_simulated=True,
    )


def get_default_brewnest_campaign_request() -> CampaignRequest:
    """Return the default 4-week simulated BrewNest Coffee launch request."""
    return CampaignRequest(
        campaign_goal=(
            "Launch a 4-week summer campaign for BrewNest Coffee's Cold Brew Starter Kit "
            "focused on busy remote workers."
        ),
        budget_usd=Decimal("5000.00"),
        duration_weeks=4,
        target_channels=("instagram", "email", "blog_seo", "paid_search_sim"),
        target_audience_hint="Remote workers replacing afternoon coffee-shop runs",
        seed_key=BREWNEST_SEED_KEY,
    )


def create_brewnest_mock_fixtures() -> dict[FixtureKey, FixtureValue]:
    """Return deterministic MockLLMProvider fixtures for the 3 Phase 3 agents."""
    return {
        ("market_research", "market_research_v1", BREWNEST_SEED_KEY): {
            "market_summary": (
                "[SIMULATED DEMO DATA] Fictional category snapshot indicates rising demand "
                "for convenient at-home cold brew kits among hybrid and remote workers "
                "seeking lower per-cup cost than daily cafe orders."
            ),
            "key_trends": [
                "DIY cold brew starter kits growing as an affordable alternative to cafes.",
                "Short-form prep tutorials drive higher discovery than static product photos.",
                "Subscription flexibility (skip/pause anytime) reduces first-order friction.",
            ],
            "competitors": [
                {
                    "name": "MorningRidge Roasters (fictional)",
                    "positioning": "Artisan whole-bean subscription for enthusiasts.",
                    "strength": "Strong tasting-note storytelling.",
                    "gap_opportunity": "Offers limited beginner-friendly cold brew bundles.",
                },
                {
                    "name": "ChillSip Ready (fictional)",
                    "positioning": "Ready-to-drink canned coffee packs.",
                    "strength": "Instant convenience with zero prep.",
                    "gap_opportunity": "Higher packaging waste and cost per serving.",
                },
            ],
            "opportunities": [
                "Highlight 2-minute Sunday prep for a full week of smooth cold brew.",
                "Pair Starter Kit launch with flexible pause/skip subscription messaging.",
                "Position cost savings versus weekday coffee-shop trips without hype claims.",
            ],
            "swot_highlights": [
                "Strength: Clear starter-kit entry point with warm, approachable brand voice.",
                "Opportunity: Own the mid-afternoon remote-work reset ritual.",
                "Risk: Crowded specialty coffee messaging requires simple differentiation.",
            ],
            "confidence_note": (
                "Simulated Demo Mode fixture for workflow verification only — "
                "not live market research."
            ),
            "data_origin": "simulated_demo",
        },
        ("campaign_strategy", "campaign_strategy_v1", BREWNEST_SEED_KEY): {
            "campaign_name": "BrewNest Summer Cold Brew Reset (Simulated)",
            "objective": (
                "Generate qualified first-time orders for the Cold Brew Starter Kit over "
                "4 weeks using simulated channel allocation of $5,000.00."
            ),
            "core_message": (
                "Skip the midday cafe line — smooth cafe-style cold brew ready in your fridge."
            ),
            "target_segment_summary": (
                "Urban remote workers who drink iced coffee 3-5 times weekly and want "
                "fast, dependable at-home quality."
            ),
            "channel_plan": [
                {
                    "channel": "instagram",
                    "share_percent": 40,
                    "allocated_budget_usd": "2000.00",
                    "rationale": "Visual prep reels showcase simplicity and texture.",
                },
                {
                    "channel": "email",
                    "share_percent": 25,
                    "allocated_budget_usd": "1250.00",
                    "rationale": "Warm welcome and launch reminders convert existing subscribers.",
                },
                {
                    "channel": "blog_seo",
                    "share_percent": 20,
                    "allocated_budget_usd": "1000.00",
                    "rationale": "Evergreen cold-brew ratio guides capture high-intent searchers.",
                },
                {
                    "channel": "paid_search_sim",
                    "share_percent": 15,
                    "allocated_budget_usd": "750.00",
                    "rationale": "Simulated test capturing brand and starter-kit intent queries.",
                },
            ],
            "timeline_milestones": [
                "Week 1: Teaser prep reel + email waitlist notice (simulated).",
                "Week 2: Starter Kit launch landing page + core ad variants.",
                "Week 3: Recipe guide blog publish + customer-routine reminders.",
                "Week 4: Wrap-up reminder + performance review (simulated).",
            ],
            "kpis": [
                {
                    "metric": "Starter Kit Orders (simulated)",
                    "target_value": "150 orders",
                    "measurement_note": "Illustrative target for Demo Mode walkthrough.",
                },
                {
                    "metric": "Landing Page CTR (simulated)",
                    "target_value": "2.8%",
                    "measurement_note": "Illustrative engagement benchmark only.",
                },
                {
                    "metric": "Email Open Rate (simulated)",
                    "target_value": "34%",
                    "measurement_note": "Tracked per simulated launch email sequence.",
                },
            ],
            "success_criteria": (
                "All assets approved by human reviewer before any simulated or future live launch."
            ),
        },
        ("content_copywriting", "content_copywriting_v1", BREWNEST_SEED_KEY): {
            "campaign_name": "BrewNest Summer Cold Brew Reset (Simulated)",
            "assets": [
                {
                    "asset_id": "bn_lp_01",
                    "asset_type": "landing_page_hero",
                    "channel": "web",
                    "headline": "Your 3 PM Iced Coffee, Without Leaving Your Desk",
                    "body": (
                        "Meet the BrewNest Cold Brew Starter Kit: steep once on Sunday night, "
                        "pour smooth cold brew all week. Simple steps, flexible refills, "
                        "and cafe-style flavor right from your fridge."
                    ),
                    "cta": "Explore the Starter Kit",
                    "variant_label": "A",
                    "tone_notes": "Warm, direct, practical remote-work angle.",
                },
                {
                    "asset_id": "bn_ig_01",
                    "asset_type": "social_ad_copy",
                    "channel": "instagram",
                    "headline": "2 Minutes of Prep. 5 Smooth Afternoons.",
                    "body": (
                        "Stop losing half your break to a coffee-shop queue. Steep BrewNest "
                        "overnight and keep chilled, balanced cold brew ready whenever "
                        "your calendar finally slows down."
                    ),
                    "cta": "See How It Works",
                    "variant_label": "A",
                    "tone_notes": "Short hook built for prep-video caption.",
                },
                {
                    "asset_id": "bn_em_01",
                    "asset_type": "email_teaser",
                    "channel": "email",
                    "headline": "Meet Your New Summer Desk Ritual",
                    "body": (
                        "Hi there — ready for smoother iced coffee without daily cafe runs? "
                        "Our Cold Brew Starter Kit pairs fresh-roasted beans with an easy "
                        "steep guide so great cold brew stays effortless all week."
                    ),
                    "cta": "Preview the Launch Kit",
                    "variant_label": "A",
                    "tone_notes": "Friendly launch teaser with zero pushy urgency.",
                },
            ],
            "brand_voice_notes": (
                "Keeps BrewNest warm, straightforward, and craft-focused while avoiding "
                "all prohibited health or exaggerated claims."
            ),
        },
    }
