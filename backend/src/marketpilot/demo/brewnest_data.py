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
        budget_usd=Decimal("500.00"),
        duration_weeks=4,
        target_channels=("instagram", "email", "blog_seo", "paid_search_sim"),
        target_audience_hint="Remote workers replacing afternoon coffee-shop runs",
        seed_key=BREWNEST_SEED_KEY,
    )


def create_brewnest_mock_fixtures() -> dict[FixtureKey, FixtureValue]:
    """Return deterministic MockLLMProvider fixtures for all 10 BrewNest Workflow A agents."""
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
                "4 weeks using simulated channel allocation of $500.00."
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
                    "allocated_budget_usd": "200.00",
                    "rationale": "Visual prep reels showcase simplicity and texture.",
                },
                {
                    "channel": "email",
                    "share_percent": 25,
                    "allocated_budget_usd": "125.00",
                    "rationale": "Warm welcome and launch reminders convert existing subscribers.",
                },
                {
                    "channel": "blog_seo",
                    "share_percent": 20,
                    "allocated_budget_usd": "100.00",
                    "rationale": "Evergreen cold-brew ratio guides capture high-intent searchers.",
                },
                {
                    "channel": "paid_search_sim",
                    "share_percent": 15,
                    "allocated_budget_usd": "75.00",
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
        ("audience_persona", "audience_persona_v1", BREWNEST_SEED_KEY): {
            "personas": [
                {
                    "persona_id": "bn_persona_remote_maya",
                    "name": "Maya — Hybrid Product Designer (fictional)",
                    "role_or_lifestyle": "Works remotely 4 days/week and drinks iced coffee daily",
                    "demographics": "Age 26-34, metro apartments, mid-to-high coffee spend",
                    "goals": [
                        "Cut daily cafe runs without giving up smooth iced coffee flavor.",
                        "Keep afternoon coffee prep under 2 minutes between meetings.",
                    ],
                    "pain_points": [
                        "Store-bought iced coffee tastes overly sweet or watery.",
                        "Cafe delivery fees add up fast during warm months.",
                    ],
                    "buying_objections": [
                        "Worried cold brew setup requires specialty gear or mess.",
                        "Skeptical about subscription lock-in before tasting the beans.",
                    ],
                    "messaging_angles": [
                        "Steep once on Sunday, pour smooth iced coffee all week.",
                        "Pause or skip refills anytime with zero commitment.",
                    ],
                    "preferred_channels": ["instagram", "email", "blog_seo"],
                    "campaign_fit_note": "Primary match for Cold Brew Starter Kit launch.",
                },
                {
                    "persona_id": "bn_persona_busy_dev",
                    "name": "Devon — Early-Career Engineer (fictional)",
                    "role_or_lifestyle": "Fast weekday routines, buys practical starter bundles",
                    "demographics": "Age 24-31, urban renter, mobile-first shopper",
                    "goals": [
                        "Repeatable morning brew routine without bitterness.",
                        "Simple ratio chart that works every time.",
                    ],
                    "pain_points": [
                        "Inconsistent home brew results with hot pour-over.",
                        "Overwhelmed by snobby specialty coffee jargon.",
                    ],
                    "buying_objections": [
                        "Unsure whether coarse-grind refill packs fit their fridge space.",
                    ],
                    "messaging_angles": [
                        "Clear 1-step steep guide included in every starter box.",
                        "Compact carafe fits standard apartment fridge shelves.",
                    ],
                    "preferred_channels": ["paid_search_sim", "blog_seo", "instagram"],
                    "campaign_fit_note": "Strong secondary converter via search and checklists.",
                },
            ],
            "primary_segment": (
                "Urban hybrid and remote workers seeking smooth, low-effort iced coffee at home."
            ),
            "demographics": [
                "Ages 24-34 (simulated ICP range)",
                "Urban apartment dwellers working from home 3-5 days weekly",
            ],
            "customer_goals": [
                "Consistent cafe-style cold brew at home in under 2 minutes per pour.",
                "Predictable monthly coffee spend without daily cafe queues.",
            ],
            "pain_points": [
                "Daily cafe runs interrupt focus and inflate weekly budgets.",
                "Complicated brewing equipment discourages beginners.",
            ],
            "buying_objections": [
                "Concerned about mess or steep timing mistakes.",
                "Prefers trying a starter kit without rigid subscription lock-in.",
            ],
            "messaging_angles": [
                "Sunday 2-minute prep for 5 smooth weekday afternoons.",
                "Straightforward taste notes and pause-anytime flexibility.",
            ],
            "channel_preferences": ["instagram", "email", "blog_seo", "paid_search_sim"],
            "data_origin": "simulated_demo",
        },
        ("seo_keyword", "seo_keyword_v1", BREWNEST_SEED_KEY): {
            "primary_keywords": [
                "cold brew starter kit",
                "easy home cold brew recipe",
            ],
            "secondary_keywords": [
                "cold brew concentrate ratio",
                "iced coffee meal prep at home",
                "beginner cold brew carafe",
            ],
            "keyword_clusters": [
                {
                    "cluster_name": "Starter Kit Setup",
                    "search_intent": "commercial",
                    "primary_keyword": "cold brew starter kit",
                    "secondary_keywords": [
                        "beginner cold brew carafe",
                        "best starter kit for iced coffee",
                    ],
                    "simulated_monthly_volume": 3200,
                    "target_page_title": "Cold Brew Starter Kit Guide for Busy Mornings",
                    "meta_description": (
                        "See what is inside a beginner cold brew starter kit and how to prep "
                        "smooth iced coffee for the whole workweek."
                    ),
                },
                {
                    "cluster_name": "Sunday Prep Ratios",
                    "search_intent": "informational",
                    "primary_keyword": "easy home cold brew recipe",
                    "secondary_keywords": [
                        "cold brew concentrate ratio",
                        "iced coffee meal prep at home",
                    ],
                    "simulated_monthly_volume": 6400,
                    "target_page_title": "Easy Home Cold Brew Ratio Chart (Simulated Guide)",
                    "meta_description": (
                        "Simple overnight steeping ratios, grind tips, and fridge storage "
                        "guidance for smooth homemade cold brew."
                    ),
                },
            ],
            "search_intent": {
                "cold brew starter kit": "commercial",
                "easy home cold brew recipe": "informational",
            },
            "pillar_topics": ["Home Cold Brew Essentials for Remote Workers"],
            "cluster_topics": [
                "Cold Brew Concentrate vs Ready-to-Drink Ratios",
                "How to Fit Cold Brew Meal Prep Into 2 Minutes on Sunday",
            ],
            "meta_titles": [
                "Cold Brew Starter Kit Guide for Busy Mornings",
                "Easy Home Cold Brew Ratio Chart (Simulated Guide)",
            ],
            "meta_descriptions": [
                "Practical cold brew starter checklist for remote workers.",
                "Step-by-step overnight steep ratios with zero guesswork.",
            ],
            "internal_linking": [
                "Link ratio guide back to the Cold Brew Starter Kit landing page.",
            ],
            "data_origin": "simulated_demo",
        },
        ("creative_direction", "creative_direction_v1", BREWNEST_SEED_KEY): {
            "concepts": [
                {
                    "concept_id": "bn_cr_01",
                    "title": "Sunlit Desk Pour",
                    "channel": "instagram",
                    "visual_direction": (
                        "Warm morning daylight streaming across a clean home desk as chilled "
                        "cold brew pours slowly over clear ice cubes."
                    ),
                    "composition_note": "Vertical 9:16 framing with glass centered and copy top.",
                    "image_prompt": (
                        "Editorial product photo of minimalist glass carafe pouring amber "
                        "cold brew over crystal ice on oak desk, warm morning sunlight, "
                        "clean negative space for typography, natural tones, no text."
                    ),
                },
                {
                    "concept_id": "bn_cr_02",
                    "title": "Two-Minute Sunday Ritual",
                    "channel": "web",
                    "visual_direction": (
                        "Clean overhead flatlay showing coarse-ground beans, reusable mesh "
                        "filter, glass carafe, and simple numbered step cards."
                    ),
                    "composition_note": "Horizontal 16:9 hero banner with calm warm background.",
                    "image_prompt": (
                        "Overhead minimalist coffee flatlay with roasted coffee beans, "
                        "glass cold brew pitcher, stainless scoop on warm stone countertop, "
                        "soft diffused window light, inviting craft aesthetic, no logos."
                    ),
                },
            ],
            "creative_rationale": (
                "Emphasizes calm, tactile simplicity so remote workers picture upgrading "
                "their 3 PM break without intimidating barista equipment."
            ),
            "visual_guidelines": [
                "Prefer natural window light over harsh studio flash.",
                "Keep backgrounds uncluttered with authentic home-desk props.",
            ],
            "color_palette": [
                "#2C1E16 Espresso",
                "#D9B99B Oat Milk",
                "#F5EFE6 Cream",
                "#4F6D7A Slate",
            ],
            "typography_guidance": [
                "Pair clean geometric sans-serif headings with high-legibility body text.",
                "Maintain strong contrast for mobile caption overlays.",
            ],
            "image_prompts": [
                "Minimalist carafe pouring cold brew over ice on oak desk, warm sunlight.",
                "Overhead flatlay of coarse coffee beans and carafe on warm stone surface.",
            ],
            "composition_notes": [
                "Reserve upper third of vertical reels for short hook text.",
                "Keep hero product visible in left-center for landing page CTAs.",
            ],
            "asset_requirements": [
                {
                    "asset_type": "instagram_reel_cover",
                    "dimensions_or_ratio": "1080x1920 (9:16)",
                    "channel": "instagram",
                    "notes": "Text-only specification; no binary image generated.",
                },
                {
                    "asset_type": "landing_hero_banner",
                    "dimensions_or_ratio": "1920x1080 (16:9)",
                    "channel": "web",
                    "notes": "Leave right third clear for headline and CTA overlay.",
                },
            ],
            "is_simulated": True,
        },
        ("social_media", "social_media_v1", BREWNEST_SEED_KEY): {
            "platform": "instagram",
            "posts": [
                {
                    "post_id": "bn_soc_ig_01",
                    "platform": "instagram",
                    "content_type": "reel_caption",
                    "caption": (
                        "Two minutes on Sunday night means smooth iced coffee ready for every "
                        "3 PM meeting break all week. Simple steps, zero cafe queue."
                    ),
                    "hashtags": ["#ColdBrewAtHome", "#RemoteWorkRitual", "#BrewNestCoffee"],
                    "schedule_note": "Week 1 Tue 9:00 AM local (draft schedule only).",
                    "cta": "Explore the Starter Kit",
                    "requires_approval": True,
                },
                {
                    "post_id": "bn_soc_li_01",
                    "platform": "linkedin",
                    "content_type": "carousel_intro",
                    "caption": (
                        "Afternoon breaks feel better when great iced coffee is already chilled "
                        "in the fridge. Here is our 3-step Sunday setup for busy remote teams."
                    ),
                    "hashtags": ["#WorkFromHome", "#SimpleRoutines", "#SpecialtyCoffee"],
                    "schedule_note": "Week 2 Thu 10:30 AM local (draft schedule only).",
                    "cta": "Read the Prep Guide",
                    "requires_approval": True,
                },
            ],
            "captions": [
                "Two minutes on Sunday night means smooth iced coffee ready all week.",
                "Our 3-step Sunday cold brew setup for busy remote workdays.",
            ],
            "hashtags": ["#ColdBrewAtHome", "#RemoteWorkRitual", "#BrewNestCoffee"],
            "content_type": "multi_platform_launch_pack",
            "schedule_notes": [
                "Week 1: Teaser reel on Instagram ($200 simulated channel allocation).",
                "Week 2: Practical routine carousel on LinkedIn (organic draft).",
            ],
            "campaign_alignment": (
                "Supports the $500.00 BrewNest Cold Brew Starter Kit launch with warm, "
                "low-effort afternoon reset messaging."
            ),
            "simulated_action_payloads": [
                {
                    "tool_name": "sim_publish_social",
                    "action_type": "social_post",
                    "post_id": "bn_soc_ig_01",
                    "platform": "instagram",
                    "caption": (
                        "Two minutes on Sunday night means smooth iced coffee ready for every "
                        "3 PM meeting break all week."
                    ),
                    "hashtags": ["#ColdBrewAtHome", "#BrewNestCoffee"],
                    "is_simulated": True,
                }
            ],
            "is_simulated": True,
        },
        ("email_marketing", "email_marketing_v1", BREWNEST_SEED_KEY): {
            "email_sequences": [
                {
                    "email_id": "bn_em_seq_01",
                    "sequence_type": "welcome",
                    "audience_segment": "New cold brew waitlist subscribers",
                    "subject_line": "Welcome to easier afternoons with BrewNest",
                    "preview_text": "Two minutes of Sunday prep, five days of smooth iced coffee.",
                    "email_body": (
                        "Hi there — thanks for joining the BrewNest waitlist. Our Cold Brew "
                        "Starter Kit was built for busy weekdays: steep coarse beans overnight, "
                        "chill in your fridge, and pour cafe-style flavor whenever "
                        "you need a break."
                    ),
                    "cta": "See What's Inside the Kit",
                    "send_day_offset": 0,
                    "variants": [
                        {
                            "variant_label": "B",
                            "subject_line": "Your 3 PM iced coffee, simplified",
                            "preview_text": "Meet the Sunday setup replacing afternoon cafe lines.",
                            "cta": "Explore the Starter Kit",
                        }
                    ],
                    "requires_approval": True,
                },
                {
                    "email_id": "bn_em_seq_02",
                    "sequence_type": "product_launch",
                    "audience_segment": "Waitlist readers who opened welcome email",
                    "subject_line": "The Cold Brew Starter Kit is ready to preview",
                    "preview_text": "Simple step chart included; pause or skip refills anytime.",
                    "email_body": (
                        "Ready to skip midday delivery fees? Preview the BrewNest Starter Kit "
                        "complete with fresh single-origin beans and a straightforward ratio guide."
                    ),
                    "cta": "Preview the Launch Kit",
                    "send_day_offset": 3,
                    "variants": [],
                    "requires_approval": True,
                },
                {
                    "email_id": "bn_em_seq_03",
                    "sequence_type": "reminder",
                    "audience_segment": "Engaged readers who have not explored the kit",
                    "subject_line": "Quick reminder: your Sunday cold brew checklist",
                    "preview_text": "Bookmark the 1-minute prep guide for next week.",
                    "email_body": (
                        "Here is our one-page steep guide so you can keep iced coffee simple "
                        "all summer long. No rush — explore the kit whenever you are ready."
                    ),
                    "cta": "View the Steep Guide",
                    "send_day_offset": 7,
                    "variants": [],
                    "requires_approval": True,
                },
            ],
            "audience_segments": [
                "New cold brew waitlist subscribers",
                "Waitlist readers who opened welcome email",
                "Engaged readers who have not explored the kit",
            ],
            "subject_lines": [
                "Welcome to easier afternoons with BrewNest",
                "The Cold Brew Starter Kit is ready to preview",
                "Quick reminder: your Sunday cold brew checklist",
            ],
            "preview_text": [
                "Two minutes of Sunday prep, five days of smooth iced coffee.",
                "Simple step chart included; pause or skip refills anytime.",
                "Bookmark the 1-minute prep guide for next week.",
            ],
            "email_body": [
                "Welcome email introducing the 2-minute Sunday steep ritual.",
                "Launch email highlighting flexible refills and Starter Kit checklist.",
                "Gentle reminder linking back to the ratio chart.",
            ],
            "variants": [
                {
                    "variant_label": "B",
                    "subject_line": "Your 3 PM iced coffee, simplified",
                    "preview_text": "Meet the Sunday setup replacing afternoon cafe lines.",
                    "cta": "Explore the Starter Kit",
                }
            ],
            "send_cadence": ["Day 0: Welcome", "Day 3: Product Launch", "Day 7: Reminder"],
            "simulated_action_payloads": [
                {
                    "tool_name": "sim_send_email",
                    "action_type": "email_send",
                    "email_id": "bn_em_seq_01",
                    "audience_segment": "New cold brew waitlist subscribers",
                    "subject_line": "Welcome to easier afternoons with BrewNest",
                    "preview_text": "Two minutes of Sunday prep, five days of smooth iced coffee.",
                    "is_simulated": True,
                }
            ],
            "is_simulated": True,
        },
        ("brand_safety", "brand_safety_v1", BREWNEST_SEED_KEY): {
            "decision": "pass",
            "findings": [],
            "deterministic_risk_flags": [],
            "unsupported_claims": [],
            "content_sources_reviewed": [],
            "reviewer_summary": (
                "Simulated qualitative review found warm, straightforward brand voice with "
                "no exaggerated hype. Deterministic prohibited-claim validator also runs outside "
                "the prompt and overrides this decision if any blocked phrase is found."
            ),
        },
        ("analytics_optimization", "analytics_optimization_v1", BREWNEST_SEED_KEY): {
            "kpi_summaries": [
                {
                    "metric": "Starter Kit Orders (simulated)",
                    "target_value": "150 orders",
                    "actual_value": "118 orders (simulated)",
                    "status": "at_risk",
                    "note": "Illustrative Demo Mode projection at mid-campaign checkpoint.",
                },
                {
                    "metric": "Email Open Rate (simulated)",
                    "target_value": "34%",
                    "actual_value": "37% (simulated)",
                    "status": "exceeded",
                    "note": "Simulated waitlist welcome sequence outperformed benchmark.",
                },
            ],
            "channel_performance": [
                {
                    "channel": "instagram",
                    "impressions": 24000,
                    "clicks": 720,
                    "conversions": 46,
                    "ctr_percent": "3.00",
                    "conversion_rate_percent": "6.39",
                    "spend_usd": "200.00",
                    "revenue_usd": "1840.00",
                    "roas": "9.20",
                    "status": "strong",
                },
                {
                    "channel": "email",
                    "impressions": 4500,
                    "clicks": 405,
                    "conversions": 42,
                    "ctr_percent": "9.00",
                    "conversion_rate_percent": "10.37",
                    "spend_usd": "125.00",
                    "revenue_usd": "1680.00",
                    "roas": "13.44",
                    "status": "strong",
                },
                {
                    "channel": "blog_seo",
                    "impressions": 8000,
                    "clicks": 240,
                    "conversions": 20,
                    "ctr_percent": "3.00",
                    "conversion_rate_percent": "8.33",
                    "spend_usd": "100.00",
                    "revenue_usd": "800.00",
                    "roas": "8.00",
                    "status": "average",
                },
                {
                    "channel": "paid_search_sim",
                    "impressions": 3200,
                    "clicks": 96,
                    "conversions": 10,
                    "ctr_percent": "3.00",
                    "conversion_rate_percent": "10.42",
                    "spend_usd": "75.00",
                    "revenue_usd": "400.00",
                    "roas": "5.33",
                    "status": "underperforming",
                },
            ],
            "performance_insights": [
                "[SIMULATED DEMO DATA] Email and Instagram generated the highest simulated return.",
                "[SIMULATED DEMO DATA] Total simulated channel spend aligns with $500.00 budget.",
            ],
            "underperforming_channels": ["paid_search_sim"],
            "optimization_recommendations": [
                "Shift $25.00 of simulated next-cycle budget from paid_search_sim to email.",
                "Refresh Instagram reel cover hook using top-performing Sunday prep angle.",
            ],
            "experiments": [
                {
                    "experiment_id": "bn_exp_01",
                    "channel": "email",
                    "hypothesis": (
                        "Testing Variant B subject line on Day 0 welcome email raises CTR."
                    ),
                    "metric_to_watch": "email_ctr",
                    "duration_days": 14,
                },
                {
                    "experiment_id": "bn_exp_02",
                    "channel": "instagram",
                    "hypothesis": "Adding a 2-second ratio card boosts saves on prep reels.",
                    "metric_to_watch": "reel_save_rate",
                    "duration_days": 14,
                },
            ],
            "data_origin": "simulated_demo",
        },
    }
