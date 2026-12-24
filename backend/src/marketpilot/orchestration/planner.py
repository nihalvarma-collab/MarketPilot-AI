"""Deterministic intent classification and validated TaskPlan DAG builder."""

from collections import deque
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from marketpilot.agents.registry import AgentRegistry


class WorkflowIntent(StrEnum):
    """Supported high-level workflow intents."""

    FULL_CAMPAIGN = "full_campaign"
    STRATEGY_ONLY = "strategy_only"
    SEO_CONTENT_STRATEGY = "seo_content_strategy"


class TaskNode(BaseModel):
    """Single task inside a validated workflow TaskPlan DAG."""

    model_config = ConfigDict(frozen=True)

    task_id: str = Field(min_length=2, max_length=64)
    agent_id: str = Field(min_length=2, max_length=64)
    depends_on: tuple[str, ...] = ()
    description: str = Field(min_length=3, max_length=300)
    acceptance_criteria: str = Field(min_length=3, max_length=300)


class TaskPlan(BaseModel):
    """Validated acyclic task graph (DAG) produced by the planner."""

    model_config = ConfigDict(frozen=True)

    intent: WorkflowIntent
    tasks: tuple[TaskNode, ...] = Field(min_length=1)
    max_tasks: int = Field(default=15, ge=1, le=50)
    missing_agents: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _validate_dag(self) -> "TaskPlan":
        if len(self.tasks) > self.max_tasks:
            raise ValueError(
                f"TaskPlan has {len(self.tasks)} tasks, exceeding max_tasks={self.max_tasks}."
            )

        task_ids = [task.task_id for task in self.tasks]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("TaskPlan contains duplicate task_id values.")

        known_ids = set(task_ids)
        for task in self.tasks:
            if task.task_id in task.depends_on:
                raise ValueError(f"Task '{task.task_id}' cannot depend on itself.")
            if len(task.depends_on) != len(set(task.depends_on)):
                raise ValueError(f"Task '{task.task_id}' contains duplicate dependencies.")
            missing_deps = set(task.depends_on) - known_ids
            if missing_deps:
                missing_list = ", ".join(sorted(missing_deps))
                raise ValueError(
                    f"Task '{task.task_id}' references unknown dependencies: {missing_list}."
                )

        # Kahn's algorithm confirms the graph is strictly acyclic.
        order = self.topological_order()
        if len(order) != len(self.tasks):
            raise ValueError("TaskPlan contains a dependency cycle.")

        return self

    def topological_order(self) -> tuple[str, ...]:
        """Return task IDs in valid execution order using Kahn's algorithm."""
        indegree: dict[str, int] = {task.task_id: len(task.depends_on) for task in self.tasks}
        dependents: dict[str, list[str]] = {task.task_id: [] for task in self.tasks}
        for task in self.tasks:
            for dep in task.depends_on:
                dependents[dep].append(task.task_id)

        ready = deque(sorted(tid for tid, deg in indegree.items() if deg == 0))
        ordered: list[str] = []
        while ready:
            current = ready.popleft()
            ordered.append(current)
            for nxt in sorted(dependents[current]):
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    ready.append(nxt)
        return tuple(ordered)

    @property
    def is_executable_now(self) -> bool:
        """Return True when every agent required by the plan is active."""
        return len(self.missing_agents) == 0


def classify_intent(
    campaign_goal: str,
    *,
    include_copywriting: bool = True,
) -> WorkflowIntent:
    """Classify a user goal deterministically (no LLM needed in Mock Mode)."""
    normalized = campaign_goal.strip().lower()
    seo_keywords = ("seo", "keyword", "organic traffic", "pillar page", "search intent")
    if any(keyword in normalized for keyword in seo_keywords):
        return WorkflowIntent.SEO_CONTENT_STRATEGY
    if not include_copywriting:
        return WorkflowIntent.STRATEGY_ONLY
    return WorkflowIntent.FULL_CAMPAIGN


def build_task_plan(
    intent: WorkflowIntent,
    *,
    include_copywriting: bool = True,
    max_tasks: int = 15,
    registry: AgentRegistry | None = None,
) -> TaskPlan:
    """Construct a validated TaskPlan DAG for the classified workflow intent."""
    tasks: list[TaskNode] = [
        TaskNode(
            task_id="t_research",
            agent_id="market_research",
            depends_on=(),
            description="Analyze market trends, competitors, and growth opportunities.",
            acceptance_criteria="Validated MarketResearchReport with proper data_origin label.",
        )
    ]

    if intent == WorkflowIntent.SEO_CONTENT_STRATEGY:
        tasks.append(
            TaskNode(
                task_id="t_seo",
                agent_id="seo_keyword",
                depends_on=("t_research",),
                description="Build keyword clusters, search intent map, and content gaps.",
                acceptance_criteria="Planned SEO agent output (Phase 8A).",
            )
        )
        tasks.append(
            TaskNode(
                task_id="t_strategy",
                agent_id="campaign_strategy",
                depends_on=("t_research", "t_seo"),
                description="Sequence SEO clusters into a phased editorial campaign roadmap.",
                acceptance_criteria="Channel shares total 100% and match budget.",
            )
        )
        if include_copywriting:
            tasks.append(
                TaskNode(
                    task_id="t_copy",
                    agent_id="content_copywriting",
                    depends_on=("t_strategy",),
                    description="Draft pillar outlines and sample content briefs.",
                    acceptance_criteria="Assets screened for prohibited claims; approval flagged.",
                )
            )
    else:
        tasks.append(
            TaskNode(
                task_id="t_strategy",
                agent_id="campaign_strategy",
                depends_on=("t_research",),
                description="Translate research into channel mix, budget, timeline, and KPIs.",
                acceptance_criteria="Channel shares total 100% and match requested budget.",
            )
        )
        if intent == WorkflowIntent.FULL_CAMPAIGN and include_copywriting:
            tasks.append(
                TaskNode(
                    task_id="t_copy",
                    agent_id="content_copywriting",
                    depends_on=("t_strategy",),
                    description="Draft brand-aligned marketing copy assets.",
                    acceptance_criteria="Assets screened for prohibited claims; approval flagged.",
                )
            )

    missing_agents: list[str] = []
    if registry is not None:
        for task in tasks:
            if (
                not registry.has_agent(task.agent_id)
                or registry.get_metadata(task.agent_id).status != "active"
            ):
                missing_agents.append(task.agent_id)

    return TaskPlan(
        intent=intent,
        tasks=tuple(tasks),
        max_tasks=max_tasks,
        missing_agents=tuple(dict.fromkeys(missing_agents)),
    )
