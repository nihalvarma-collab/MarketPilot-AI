"""Unit tests for intent classification and validated TaskPlan DAGs."""

import pytest
from pydantic import ValidationError

from marketpilot.agents import build_default_registry
from marketpilot.orchestration import (
    TaskNode,
    TaskPlan,
    WorkflowIntent,
    build_task_plan,
    classify_intent,
)


def test_classify_intent_variants() -> None:
    assert classify_intent("Launch a 4-week coffee campaign") == WorkflowIntent.FULL_CAMPAIGN
    assert (
        classify_intent("Launch a coffee campaign", include_copywriting=False)
        == WorkflowIntent.STRATEGY_ONLY
    )
    assert (
        classify_intent("Build a 90-day SEO and keyword strategy for organic traffic")
        == WorkflowIntent.SEO_CONTENT_STRATEGY
    )
    assert (
        classify_intent("Run an analytics review for last month")
        == WorkflowIntent.ANALYTICS_REVIEW
    )
    assert (
        classify_intent("Prepare channel prep social and email sequence")
        == WorkflowIntent.CHANNEL_PREPARATION
    )
    assert (
        classify_intent(
            "Launch a coffee campaign",
            explicit_intent=WorkflowIntent.ANALYTICS_REVIEW,
        )
        == WorkflowIntent.ANALYTICS_REVIEW
    )


def test_all_five_task_plans_are_executable_with_10_active_agents() -> None:
    registry = build_default_registry()

    full_plan = build_task_plan(WorkflowIntent.FULL_CAMPAIGN, registry=registry)
    assert full_plan.is_executable_now is True
    assert full_plan.missing_agents == ()
    assert set(full_plan.ordered_agent_ids()) == {
        "market_research",
        "audience_persona",
        "campaign_strategy",
        "content_copywriting",
        "creative_direction",
        "social_media",
        "email_marketing",
        "brand_safety",
        "analytics_optimization",
    }

    seo_plan = build_task_plan(WorkflowIntent.SEO_CONTENT_STRATEGY, registry=registry)
    assert seo_plan.is_executable_now is True
    assert seo_plan.missing_agents == ()
    assert seo_plan.ordered_agent_ids() == (
        "market_research",
        "audience_persona",
        "seo_keyword",
        "campaign_strategy",
        "content_copywriting",
        "brand_safety",
    )

    strategy_plan = build_task_plan(
        WorkflowIntent.STRATEGY_ONLY,
        include_copywriting=False,
        registry=registry,
    )
    assert strategy_plan.is_executable_now is True
    assert strategy_plan.missing_agents == ()
    assert strategy_plan.ordered_agent_ids() == ("market_research", "campaign_strategy")

    channel_plan = build_task_plan(WorkflowIntent.CHANNEL_PREPARATION, registry=registry)
    assert channel_plan.is_executable_now is True
    assert channel_plan.missing_agents == ()
    assert set(channel_plan.ordered_agent_ids()) == {
        "campaign_strategy",
        "content_copywriting",
        "social_media",
        "email_marketing",
        "creative_direction",
        "brand_safety",
    }

    analytics_plan = build_task_plan(WorkflowIntent.ANALYTICS_REVIEW, registry=registry)
    assert analytics_plan.is_executable_now is True
    assert analytics_plan.missing_agents == ()
    assert analytics_plan.ordered_agent_ids() == ("analytics_optimization",)


def test_task_plan_rejects_cycles_self_deps_duplicates_unknowns_and_overflow() -> None:
    with pytest.raises(ValidationError, match="cannot depend on itself"):
        TaskPlan(
            intent=WorkflowIntent.FULL_CAMPAIGN,
            tasks=(
                TaskNode(
                    task_id="t1",
                    agent_id="market_research",
                    depends_on=("t1",),
                    description="Self loop",
                    acceptance_criteria="Never valid",
                ),
            ),
        )

    with pytest.raises(ValidationError, match="dependency cycle"):
        TaskPlan(
            intent=WorkflowIntent.FULL_CAMPAIGN,
            tasks=(
                TaskNode(
                    task_id="t1",
                    agent_id="market_research",
                    depends_on=("t2",),
                    description="Step 1",
                    acceptance_criteria="Valid",
                ),
                TaskNode(
                    task_id="t2",
                    agent_id="campaign_strategy",
                    depends_on=("t1",),
                    description="Step 2",
                    acceptance_criteria="Valid",
                ),
            ),
        )

    with pytest.raises(ValidationError, match="dependency cycle"):
        TaskPlan(
            intent=WorkflowIntent.FULL_CAMPAIGN,
            tasks=(
                TaskNode(
                    task_id="ta",
                    agent_id="market_research",
                    depends_on=("tc",),
                    description="Step A",
                    acceptance_criteria="Valid",
                ),
                TaskNode(
                    task_id="tb",
                    agent_id="campaign_strategy",
                    depends_on=("ta",),
                    description="Step B",
                    acceptance_criteria="Valid",
                ),
                TaskNode(
                    task_id="tc",
                    agent_id="content_copywriting",
                    depends_on=("tb",),
                    description="Step C",
                    acceptance_criteria="Valid",
                ),
            ),
        )

    with pytest.raises(ValidationError, match="duplicate task_id"):
        TaskPlan(
            intent=WorkflowIntent.FULL_CAMPAIGN,
            tasks=(
                TaskNode(
                    task_id="t1",
                    agent_id="market_research",
                    description="First",
                    acceptance_criteria="Valid",
                ),
                TaskNode(
                    task_id="t1",
                    agent_id="campaign_strategy",
                    description="Second",
                    acceptance_criteria="Valid",
                ),
            ),
        )

    with pytest.raises(ValidationError, match="unknown dependencies"):
        TaskPlan(
            intent=WorkflowIntent.FULL_CAMPAIGN,
            tasks=(
                TaskNode(
                    task_id="t1",
                    agent_id="market_research",
                    depends_on=("missing_task",),
                    description="Broken dep",
                    acceptance_criteria="Valid",
                ),
            ),
        )

    with pytest.raises(ValidationError, match="exceeding max_tasks"):
        TaskPlan(
            intent=WorkflowIntent.FULL_CAMPAIGN,
            max_tasks=1,
            tasks=(
                TaskNode(
                    task_id="t1",
                    agent_id="market_research",
                    description="One",
                    acceptance_criteria="Valid",
                ),
                TaskNode(
                    task_id="t2",
                    agent_id="campaign_strategy",
                    depends_on=("t1",),
                    description="Two",
                    acceptance_criteria="Valid",
                ),
            ),
        )
