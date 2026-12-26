"""Deterministic intent classification and validated TaskPlan DAG builder."""

from collections import deque
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from marketpilot.agents.registry import AgentRegistry


class WorkflowIntent(StrEnum):
    """Supported high-level deterministic workflow intents."""

    FULL_CAMPAIGN = "full_campaign"
    SEO_CONTENT_STRATEGY = "seo_content_strategy"
    STRATEGY_ONLY = "strategy_only"
    CHANNEL_PREPARATION = "channel_preparation"
    ANALYTICS_REVIEW = "analytics_review"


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

    def ordered_agent_ids(self) -> tuple[str, ...]:
        """Return agent IDs in valid topological execution order."""
        by_id = {task.task_id: task.agent_id for task in self.tasks}
        return tuple(by_id[tid] for tid in self.topological_order())

    @property
    def is_executable_now(self) -> bool:
        """Return True when every agent required by the plan is active."""
        return len(self.missing_agents) == 0


def classify_intent(
    campaign_goal: str,
    *,
    include_copywriting: bool = True,
    explicit_intent: WorkflowIntent | None = None,
) -> WorkflowIntent:
    """Classify a user goal deterministically (no LLM needed in Mock Mode)."""
    if explicit_intent is not None:
        return explicit_intent

    normalized = campaign_goal.strip().lower()
    seo_keywords = ("seo", "keyword", "organic traffic", "pillar page", "search intent")
    if any(keyword in normalized for keyword in seo_keywords):
        return WorkflowIntent.SEO_CONTENT_STRATEGY

    analytics_keywords = (
        "analytics review",
        "performance review",
        "kpi review",
        "optimization review",
        "channel performance",
        "roas review",
    )
    if any(keyword in normalized for keyword in analytics_keywords):
        return WorkflowIntent.ANALYTICS_REVIEW

    channel_keywords = (
        "channel prep",
        "channel preparation",
        "social and email",
        "email sequence",
        "creative brief",
    )
    if any(keyword in normalized for keyword in channel_keywords):
        return WorkflowIntent.CHANNEL_PREPARATION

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
    tasks: list[TaskNode] = []

    if intent == WorkflowIntent.FULL_CAMPAIGN:
        tasks.append(
            TaskNode(
                task_id="t_01_research",
                agent_id="market_research",
                depends_on=(),
                description="Analyze market trends, competitors, and growth opportunities.",
                acceptance_criteria="Validated MarketResearchReport labeled simulated_demo.",
            )
        )
        tasks.append(
            TaskNode(
                task_id="t_02_persona",
                agent_id="audience_persona",
                depends_on=("t_01_research",),
                description="Build target segments, personas, objections, and messaging angles.",
                acceptance_criteria="Validated AudiencePersonaReport labeled simulated_demo.",
            )
        )
        tasks.append(
            TaskNode(
                task_id="t_03_strategy",
                agent_id="campaign_strategy",
                depends_on=("t_01_research", "t_02_persona"),
                description="Translate research and personas into budget, channels, and KPIs.",
                acceptance_criteria="Channel shares total 100% and match requested budget.",
            )
        )
        if include_copywriting:
            tasks.extend(
                [
                    TaskNode(
                        task_id="t_04_copy",
                        agent_id="content_copywriting",
                        depends_on=("t_03_strategy",),
                        description="Draft brand-aligned marketing copy assets.",
                        acceptance_criteria="Screened for prohibited claims; approval flagged.",
                    ),
                    TaskNode(
                        task_id="t_05_creative",
                        agent_id="creative_direction",
                        depends_on=("t_03_strategy", "t_04_copy"),
                        description="Create text-only visual concepts, palettes, and prompts.",
                        acceptance_criteria="CreativeBriefPackage simulated; approval flagged.",
                    ),
                    TaskNode(
                        task_id="t_06_social",
                        agent_id="social_media",
                        depends_on=("t_03_strategy", "t_04_copy", "t_05_creative"),
                        description="Draft social posts and simulated publishing payloads.",
                        acceptance_criteria="Drafts only; approval needed for simulated publish.",
                    ),
                    TaskNode(
                        task_id="t_07_email",
                        agent_id="email_marketing",
                        depends_on=("t_03_strategy", "t_04_copy", "t_02_persona"),
                        description="Draft segmented email sequences and simulated send payloads.",
                        acceptance_criteria="Drafts only; approval required before simulated send.",
                    ),
                    TaskNode(
                        task_id="t_08_brand_safety",
                        agent_id="brand_safety",
                        depends_on=("t_04_copy", "t_05_creative", "t_06_social", "t_07_email"),
                        description="Run deterministic prohibited-claim and compliance review.",
                        acceptance_criteria="Deterministic blocks cannot be overridden by LLM.",
                    ),
                    TaskNode(
                        task_id="t_09_analytics",
                        agent_id="analytics_optimization",
                        depends_on=("t_03_strategy", "t_08_brand_safety"),
                        description="Evaluate simulated KPI metrics and optimization experiments.",
                        acceptance_criteria="AnalyticsOptimizationReport labeled simulated_demo.",
                    ),
                ]
            )
        else:
            tasks.append(
                TaskNode(
                    task_id="t_09_analytics",
                    agent_id="analytics_optimization",
                    depends_on=("t_03_strategy",),
                    description="Evaluate simulated KPI projections and optimization experiments.",
                    acceptance_criteria="AnalyticsOptimizationReport labeled simulated_demo.",
                )
            )
    elif intent == WorkflowIntent.SEO_CONTENT_STRATEGY:
        tasks.extend(
            [
                TaskNode(
                    task_id="t_01_research",
                    agent_id="market_research",
                    depends_on=(),
                    description="Analyze market trends, competitors, and search gaps.",
                    acceptance_criteria="Validated MarketResearchReport labeled simulated_demo.",
                ),
                TaskNode(
                    task_id="t_02_persona",
                    agent_id="audience_persona",
                    depends_on=("t_01_research",),
                    description="Identify home-brewer or buyer segments and search motivations.",
                    acceptance_criteria="Validated AudiencePersonaReport labeled simulated_demo.",
                ),
                TaskNode(
                    task_id="t_03_seo",
                    agent_id="seo_keyword",
                    depends_on=("t_01_research", "t_02_persona"),
                    description="Build keyword clusters, search intent map, and meta tags.",
                    acceptance_criteria="Validated SeoKeywordPlan labeled simulated_demo.",
                ),
                TaskNode(
                    task_id="t_04_strategy",
                    agent_id="campaign_strategy",
                    depends_on=("t_01_research", "t_02_persona", "t_03_seo"),
                    description="Sequence SEO clusters into a phased editorial campaign roadmap.",
                    acceptance_criteria="Channel shares total 100% and match budget.",
                ),
            ]
        )
        if include_copywriting:
            tasks.extend(
                [
                    TaskNode(
                        task_id="t_05_copy",
                        agent_id="content_copywriting",
                        depends_on=("t_04_strategy",),
                        description="Draft pillar outlines and supporting SEO content briefs.",
                        acceptance_criteria="Screened for prohibited claims; approval flagged.",
                    ),
                    TaskNode(
                        task_id="t_06_brand_safety",
                        agent_id="brand_safety",
                        depends_on=("t_05_copy",),
                        description="Screen SEO outlines for prohibited claims and brand voice.",
                        acceptance_criteria="Deterministic blocks cannot be overridden by LLM.",
                    ),
                ]
            )
    elif intent == WorkflowIntent.STRATEGY_ONLY:
        tasks.extend(
            [
                TaskNode(
                    task_id="t_01_research",
                    agent_id="market_research",
                    depends_on=(),
                    description="Analyze market trends, competitors, and growth opportunities.",
                    acceptance_criteria="Validated MarketResearchReport labeled simulated_demo.",
                ),
                TaskNode(
                    task_id="t_02_strategy",
                    agent_id="campaign_strategy",
                    depends_on=("t_01_research",),
                    description="Translate research into channel mix, budget, timeline, and KPIs.",
                    acceptance_criteria="Channel shares total 100% and match requested budget.",
                ),
            ]
        )
    elif intent == WorkflowIntent.CHANNEL_PREPARATION:
        tasks.extend(
            [
                TaskNode(
                    task_id="t_01_strategy",
                    agent_id="campaign_strategy",
                    depends_on=(),
                    description="Establish channel budget split and KPI plan for channel assets.",
                    acceptance_criteria="Channel shares total 100% and match requested budget.",
                ),
                TaskNode(
                    task_id="t_02_copy",
                    agent_id="content_copywriting",
                    depends_on=("t_01_strategy",),
                    description="Draft core messaging and headlines for launch channels.",
                    acceptance_criteria="Assets screened for prohibited claims; approval flagged.",
                ),
                TaskNode(
                    task_id="t_03_social",
                    agent_id="social_media",
                    depends_on=("t_01_strategy", "t_02_copy"),
                    description="Draft social posts and simulated publish payloads.",
                    acceptance_criteria="Drafts only; approval required before simulated publish.",
                ),
                TaskNode(
                    task_id="t_04_email",
                    agent_id="email_marketing",
                    depends_on=("t_01_strategy", "t_02_copy"),
                    description="Draft email sequences and simulated send payloads.",
                    acceptance_criteria="Drafts only; approval required before simulated send.",
                ),
                TaskNode(
                    task_id="t_05_creative",
                    agent_id="creative_direction",
                    depends_on=("t_01_strategy", "t_02_copy"),
                    description="Produce visual concepts, palette guidance, and image prompts.",
                    acceptance_criteria="CreativeBriefPackage marked simulated; approval flagged.",
                ),
                TaskNode(
                    task_id="t_06_brand_safety",
                    agent_id="brand_safety",
                    depends_on=("t_02_copy", "t_03_social", "t_04_email", "t_05_creative"),
                    description="Run deterministic prohibited-claim check across all drafts.",
                    acceptance_criteria="Deterministic safety blocks cannot be overridden by LLM.",
                ),
            ]
        )
    elif intent == WorkflowIntent.ANALYTICS_REVIEW:
        tasks.append(
            TaskNode(
                task_id="t_01_analytics",
                agent_id="analytics_optimization",
                depends_on=(),
                description="Analyze simulated channel metrics and propose optimization actions.",
                acceptance_criteria="AnalyticsOptimizationReport labeled simulated_demo.",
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
