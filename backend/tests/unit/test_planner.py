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


def test_build_task_plan_full_and_strategy_only_are_executable() -> None:
    registry = build_default_registry()
    full_plan = build_task_plan(WorkflowIntent.FULL_CAMPAIGN, registry=registry)
    assert full_plan.is_executable_now is True
    assert full_plan.topological_order() == ("t_research", "t_strategy", "t_copy")

    strategy_plan = build_task_plan(
        WorkflowIntent.STRATEGY_ONLY,
        include_copywriting=False,
        registry=registry,
    )
    assert strategy_plan.is_executable_now is True
    assert strategy_plan.topological_order() == ("t_research", "t_strategy")


def test_build_task_plan_seo_flags_planned_seo_agent() -> None:
    registry = build_default_registry()
    seo_plan = build_task_plan(WorkflowIntent.SEO_CONTENT_STRATEGY, registry=registry)
    assert seo_plan.is_executable_now is False
    assert seo_plan.missing_agents == ("seo_keyword",)
    assert seo_plan.topological_order() == ("t_research", "t_seo", "t_strategy", "t_copy")


def test_task_plan_rejects_cycles_self_deps_duplicates_unknowns_and_overflow() -> None:
    # Self-dependency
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

    # 2-node cycle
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

    # 3-node cycle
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

    # Duplicate task_id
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

    # Unknown dependency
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

    # Exceeds max_tasks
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
