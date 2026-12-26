"""LangGraph Master AI Orchestrator coordinating all 10 MarketPilot AI agents.

Supports deterministic, intent-driven workflows:
- FULL_CAMPAIGN:
    intake -> market_research -> audience_persona -> campaign_strategy
           -> content_copywriting -> creative_direction -> social_media
           -> email_marketing -> brand_safety -> analytics_optimization -> finalize
- SEO_CONTENT_STRATEGY:
    intake -> market_research -> audience_persona -> seo_keyword
           -> campaign_strategy -> content_copywriting -> brand_safety -> finalize
- STRATEGY_ONLY:
    intake -> market_research -> campaign_strategy -> finalize
- CHANNEL_PREPARATION:
    intake -> campaign_strategy -> content_copywriting -> social_media
           -> email_marketing -> creative_direction -> brand_safety -> finalize
- ANALYTICS_REVIEW:
    intake -> analytics_optimization -> finalize

Backward compatibility:
- When ``workflow_intent`` is ``None``, executes the original 3-agent sequence
  (``market_research -> campaign_strategy -> [content_copywriting]``) so existing
  callers and regression tests continue behaving identically.

All routing is deterministic and bounded by ``max_retries_per_agent``,
``max_agent_steps``, and LangGraph's ``recursion_limit``. Agents only draft
outputs and simulated payloads; publishing/sending tools never execute inside
orchestrator nodes.
"""

import logging
from decimal import Decimal
from functools import partial
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from marketpilot.agents import (
    AgentOutput,
    AgentRegistry,
    AnalyticsOptimizationAgent,
    AnalyticsOptimizationInput,
    AudiencePersonaAgent,
    AudiencePersonaInput,
    BaseAgent,
    BrandSafetyAgent,
    BrandSafetyReviewInput,
    CampaignStrategyAgent,
    CampaignStrategyInput,
    ContentCopywritingAgent,
    ContentCopywritingInput,
    CreativeDirectionAgent,
    CreativeDirectionInput,
    EmailMarketingAgent,
    EmailMarketingInput,
    MarketResearchAgent,
    MarketResearchInput,
    SeoKeywordAgent,
    SeoKeywordInput,
    SocialMediaAgent,
    SocialMediaInput,
    build_default_registry,
)
from marketpilot.core.config import Settings
from marketpilot.core.errors import (
    KillSwitchActiveError,
    MarketPilotError,
    ValidationFailureError,
)
from marketpilot.core.logging import reset_correlation_id, set_correlation_id
from marketpilot.core.tenant import Permission
from marketpilot.llm import LLMProvider
from marketpilot.orchestration.checkpointer import (
    build_checkpoint_tenant_metadata,
    build_tenant_thread_id,
    validate_tenant_thread_id,
)
from marketpilot.orchestration.guards import (
    can_retry_attempt,
    check_kill_switch,
    check_simulated_output_invariant,
    check_step_limit,
    check_workspace_mode_allowed,
)
from marketpilot.orchestration.planner import WorkflowIntent, build_task_plan
from marketpilot.orchestration.state import (
    AnalyticsOptimizationOutput,
    AudiencePersonaOutput,
    BrandSafetyReviewOutput,
    CampaignStrategyOutput,
    ContentCopywritingOutput,
    CreativeDirectionOutput,
    EmailMarketingOutput,
    ExecutionStepRecord,
    FinalWorkflowOutput,
    MarketResearchOutput,
    SeoKeywordOutput,
    SocialMediaOutput,
    WorkflowInput,
    WorkflowState,
    WorkflowStatus,
)

logger = logging.getLogger("marketpilot.orchestrator")

_ALL_AGENT_NODES: tuple[str, ...] = (
    "market_research",
    "audience_persona",
    "seo_keyword",
    "campaign_strategy",
    "content_copywriting",
    "creative_direction",
    "social_media",
    "email_marketing",
    "brand_safety",
    "analytics_optimization",
)

_OUTPUT_STATE_KEYS: tuple[tuple[str, str], ...] = (
    ("market_research", "research_output"),
    ("audience_persona", "audience_output"),
    ("seo_keyword", "seo_output"),
    ("campaign_strategy", "strategy_output"),
    ("content_copywriting", "copywriting_output"),
    ("creative_direction", "creative_output"),
    ("social_media", "social_output"),
    ("email_marketing", "email_output"),
    ("brand_safety", "brand_safety_output"),
    ("analytics_optimization", "analytics_output"),
)


def _derive_workflow_run_id(workflow_input: WorkflowInput) -> str:
    """Return a deterministic run ID when a seed_key is provided."""
    if workflow_input.campaign_request.seed_key:
        return f"run_{workflow_input.campaign_request.seed_key}_{workflow_input.correlation_id}"
    return f"run_{uuid4().hex[:12]}"


def _resolve_agent_sequence(workflow_input: WorkflowInput) -> list[str]:
    """Return deterministic node sequence for the requested intent."""
    if workflow_input.workflow_intent is None:
        seq = ["market_research", "campaign_strategy"]
        if workflow_input.include_copywriting:
            seq.append("content_copywriting")
        return seq

    plan = build_task_plan(
        workflow_input.workflow_intent,
        include_copywriting=workflow_input.include_copywriting,
    )
    # Use the explicit prompt-defined sequence ordering for predictable UX/trace.
    if workflow_input.workflow_intent == WorkflowIntent.FULL_CAMPAIGN:
        seq = ["market_research", "audience_persona", "campaign_strategy"]
        if workflow_input.include_copywriting:
            seq.extend(
                [
                    "content_copywriting",
                    "creative_direction",
                    "social_media",
                    "email_marketing",
                    "brand_safety",
                ]
            )
        seq.append("analytics_optimization")
        return seq
    if workflow_input.workflow_intent == WorkflowIntent.SEO_CONTENT_STRATEGY:
        seq = ["market_research", "audience_persona", "seo_keyword", "campaign_strategy"]
        if workflow_input.include_copywriting:
            seq.extend(["content_copywriting", "brand_safety"])
        return seq
    if workflow_input.workflow_intent == WorkflowIntent.CHANNEL_PREPARATION:
        return [
            "campaign_strategy",
            "content_copywriting",
            "social_media",
            "email_marketing",
            "creative_direction",
            "brand_safety",
        ]
    return list(plan.ordered_agent_ids())


def _collect_risk_flags(state: WorkflowState) -> tuple[tuple[str, ...], dict[str, tuple[str, ...]]]:
    flags: list[str] = []
    by_agent: dict[str, tuple[str, ...]] = {}
    for agent_id, key in _OUTPUT_STATE_KEYS:
        output: AgentOutput[Any] | None = state.get(key)  # type: ignore[assignment]
        if output is not None and output.risk_flags:
            flags.extend(output.risk_flags)
            by_agent[agent_id] = output.risk_flags
    return tuple(dict.fromkeys(flags)), by_agent


def _sum_usage(state: WorkflowState) -> tuple[int, int, Decimal]:
    input_tokens = 0
    output_tokens = 0
    total_cost = Decimal("0.000000")
    for _agent_id, key in _OUTPUT_STATE_KEYS:
        output: AgentOutput[Any] | None = state.get(key)  # type: ignore[assignment]
        if output is not None:
            input_tokens += output.input_tokens
            output_tokens += output.output_tokens
            total_cost += output.estimated_cost_usd
    return input_tokens, output_tokens, total_cost


def _requires_approval(state: WorkflowState) -> bool:
    for _agent_id, key in _OUTPUT_STATE_KEYS:
        output: AgentOutput[Any] | None = state.get(key)  # type: ignore[assignment]
        if output is not None and output.requires_approval:
            return True
    return False


class MasterOrchestrator:
    """Coordinates all 10 specialized MarketPilot AI agents safely."""

    def __init__(
        self,
        llm_provider: LLMProvider,
        settings: Settings,
        *,
        registry: AgentRegistry | None = None,
        market_research_agent: BaseAgent[Any, Any] | None = None,
        audience_persona_agent: BaseAgent[Any, Any] | None = None,
        seo_keyword_agent: BaseAgent[Any, Any] | None = None,
        campaign_strategy_agent: BaseAgent[Any, Any] | None = None,
        content_copywriting_agent: BaseAgent[Any, Any] | None = None,
        creative_direction_agent: BaseAgent[Any, Any] | None = None,
        social_media_agent: BaseAgent[Any, Any] | None = None,
        email_marketing_agent: BaseAgent[Any, Any] | None = None,
        brand_safety_agent: BaseAgent[Any, Any] | None = None,
        analytics_optimization_agent: BaseAgent[Any, Any] | None = None,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self._llm_provider = llm_provider
        self._settings = settings
        self._registry = registry or build_default_registry(
            market_research_agent=market_research_agent,
            audience_persona_agent=audience_persona_agent,
            seo_keyword_agent=seo_keyword_agent,
            campaign_strategy_agent=campaign_strategy_agent,
            content_copywriting_agent=content_copywriting_agent,
            creative_direction_agent=creative_direction_agent,
            social_media_agent=social_media_agent,
            email_marketing_agent=email_marketing_agent,
            brand_safety_agent=brand_safety_agent,
            analytics_optimization_agent=analytics_optimization_agent,
        )
        self._market_research_agent = (
            market_research_agent
            or self._registry.get_agent("market_research")
            or MarketResearchAgent()
        )
        self._audience_persona_agent = (
            audience_persona_agent
            or self._registry.get_agent("audience_persona")
            or AudiencePersonaAgent()
        )
        self._seo_keyword_agent = (
            seo_keyword_agent or self._registry.get_agent("seo_keyword") or SeoKeywordAgent()
        )
        self._campaign_strategy_agent = (
            campaign_strategy_agent
            or self._registry.get_agent("campaign_strategy")
            or CampaignStrategyAgent()
        )
        self._content_copywriting_agent = (
            content_copywriting_agent
            or self._registry.get_agent("content_copywriting")
            or ContentCopywritingAgent()
        )
        self._creative_direction_agent = (
            creative_direction_agent
            or self._registry.get_agent("creative_direction")
            or CreativeDirectionAgent()
        )
        self._social_media_agent = (
            social_media_agent or self._registry.get_agent("social_media") or SocialMediaAgent()
        )
        self._email_marketing_agent = (
            email_marketing_agent
            or self._registry.get_agent("email_marketing")
            or EmailMarketingAgent()
        )
        self._brand_safety_agent = (
            brand_safety_agent or self._registry.get_agent("brand_safety") or BrandSafetyAgent()
        )
        self._analytics_optimization_agent = (
            analytics_optimization_agent
            or self._registry.get_agent("analytics_optimization")
            or AnalyticsOptimizationAgent()
        )
        self._checkpointer = checkpointer
        self._graph = self._build_graph()

    def get_graph(self) -> Any:
        """Expose the compiled LangGraph for inspection and tests."""
        return self._graph

    def _build_graph(self) -> Any:
        builder = StateGraph(WorkflowState)

        builder.add_node("intake", self._intake_node)
        builder.add_node("market_research", self._market_research_node)
        builder.add_node("audience_persona", self._audience_persona_node)
        builder.add_node("seo_keyword", self._seo_keyword_node)
        builder.add_node("campaign_strategy", self._campaign_strategy_node)
        builder.add_node("content_copywriting", self._content_copywriting_node)
        builder.add_node("creative_direction", self._creative_direction_node)
        builder.add_node("social_media", self._social_media_node)
        builder.add_node("email_marketing", self._email_marketing_node)
        builder.add_node("brand_safety", self._brand_safety_node)
        builder.add_node("analytics_optimization", self._analytics_optimization_node)
        builder.add_node("finalize_success", self._finalize_success_node)
        builder.add_node("finalize_failure", self._finalize_failure_node)

        all_targets = {name: name for name in _ALL_AGENT_NODES}
        all_targets["finalize_success"] = "finalize_success"
        all_targets["finalize_failure"] = "finalize_failure"

        builder.add_edge(START, "intake")
        builder.add_conditional_edges("intake", self._route_after_intake, all_targets)
        for node_name in _ALL_AGENT_NODES:
            builder.add_conditional_edges(
                node_name,
                partial(self._route_after_agent, node_name=node_name),
                all_targets,
            )
        builder.add_edge("finalize_success", END)
        builder.add_edge("finalize_failure", END)

        if self._checkpointer is not None:
            return builder.compile(checkpointer=self._checkpointer)
        return builder.compile()

    def _check_kill_switch(self, state: WorkflowState) -> None:
        check_kill_switch(
            global_kill_switch=self._settings.global_kill_switch,
            workspace_kill_switch=state.get("kill_switch_active", False),
            workflow_run_id=state["workflow_run_id"],
        )

    def _fail_state(
        self,
        state: WorkflowState,
        error: MarketPilotError,
        *,
        node_name: str,
        agent_id: str | None = None,
        attempt_number: int = 1,
        status: WorkflowStatus = WorkflowStatus.FAILED,
        allow_retry: bool = False,
        next_step: int | None = None,
    ) -> dict[str, Any]:
        step_num = next_step if next_step is not None else state.get("step_count", 0) + 1
        trace = list(state.get("execution_trace", []))
        trace.append(
            ExecutionStepRecord(
                step_number=step_num,
                node_name=node_name,
                agent_id=agent_id,
                attempt_number=attempt_number,
                status="retrying" if allow_retry else status.value,
                error_code=error.code,
                error_message=error.message,
                is_simulated=state.get("is_simulated", True),
            )
        )
        logger.warning(
            "Workflow node error",
            extra={
                "workflow_run_id": state["workflow_run_id"],
                "node_name": node_name,
                "agent_id": agent_id,
                "attempt": attempt_number,
                "error_code": error.code,
                "retrying": allow_retry,
            },
        )
        return {
            "status": WorkflowStatus.RUNNING if allow_retry else status,
            "step_count": step_num,
            "pending_retry_node": node_name if allow_retry else None,
            "last_error": error.to_envelope(correlation_id=state["correlation_id"]),
            "execution_trace": trace,
        }

    async def _intake_node(self, state: WorkflowState) -> dict[str, Any]:
        tenant = state["tenant_context"]
        warnings = list(state.get("warnings", []))

        try:
            self._check_kill_switch(state)
            tenant.require_permission(Permission.RUN_CAMPAIGNS)
            check_workspace_mode_allowed(workspace_mode=tenant.workspace_mode)
        except KillSwitchActiveError as exc:
            return self._fail_state(
                state,
                exc,
                node_name="intake",
                status=WorkflowStatus.CANCELLED,
            )
        except MarketPilotError as exc:
            return self._fail_state(state, exc, node_name="intake")

        if tenant.is_demo:
            warnings.append(
                "DEMO MODE: All research, personas, SEO volumes, budgets, creative briefs, "
                "drafts, and analytics are simulated."
            )

        step_num = state.get("step_count", 0) + 1
        trace = list(state.get("execution_trace", []))
        trace.append(
            ExecutionStepRecord(
                step_number=step_num,
                node_name="intake",
                attempt_number=1,
                status="completed",
                is_simulated=tenant.is_demo,
            )
        )
        logger.info(
            "Workflow intake validated",
            extra={
                "workflow_run_id": state["workflow_run_id"],
                "workspace_mode": tenant.workspace_mode.value,
                "workflow_intent": (
                    state["workflow_intent"].value
                    if state.get("workflow_intent") is not None
                    else "legacy_3_agent"
                ),
                "include_copywriting": state["include_copywriting"],
            },
        )
        return {
            "status": WorkflowStatus.RUNNING,
            "is_simulated": tenant.is_demo,
            "step_count": step_num,
            "pending_retry_node": None,
            "last_error": None,
            "warnings": warnings,
            "execution_trace": trace,
        }

    async def _execute_agent_step(
        self,
        state: WorkflowState,
        *,
        node_name: str,
        output_key: str,
        output_model: type[AgentOutput[Any]],
        agent: BaseAgent[Any, Any],
        agent_input: BaseModel,
        input_artifact_ids: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        attempt_counts = dict(state.get("attempt_counts", {}))
        attempt = attempt_counts.get(node_name, 0) + 1
        max_steps = state["max_agent_steps"]
        current_steps = state.get("step_count", 0)

        try:
            self._check_kill_switch(state)
        except KillSwitchActiveError as exc:
            return self._fail_state(
                state,
                exc,
                node_name=node_name,
                agent_id=agent.agent_id,
                attempt_number=attempt,
                status=WorkflowStatus.CANCELLED,
            )

        try:
            check_step_limit(current_steps=current_steps, max_steps=max_steps)
        except ValidationFailureError as exc:
            return self._fail_state(
                state,
                exc,
                node_name=node_name,
                agent_id=agent.agent_id,
                attempt_number=attempt,
                next_step=current_steps,
            )

        attempt_counts[node_name] = attempt
        step_num = current_steps + 1
        artifact_id = f"{state['workflow_run_id']}:{agent.agent_id}:v1"

        try:
            output = await agent.run(
                agent_input,
                llm_provider=self._llm_provider,
                artifact_id=artifact_id,
                correlation_id=state["correlation_id"],
                seed_key=state["campaign_request"].seed_key,
                input_artifact_ids=input_artifact_ids,
            )
            # Strictly enforce simulated output invariant when running Mock Mode so
            # a broken mock can never spoof live provenance. Non-mock providers (e.g.
            # Gemini) legitimately return is_simulated=False while external tools,
            # publishing, approvals, and Brand Safety stay Demo-restricted.
            if getattr(self._llm_provider, "provider_name", "mock") == "mock":
                check_simulated_output_invariant(
                    is_demo=state["tenant_context"].is_demo,
                    output_is_simulated=output.is_simulated,
                )
            # Re-wrap generic AgentOutput into a concrete module-level subclass
            # so checkpoint serialization preserves the typed payload safely.
            output = output_model(
                **{
                    field_name: getattr(output, field_name)
                    for field_name in AgentOutput.model_fields
                }
            )
        except MarketPilotError as exc:
            should_retry = can_retry_attempt(
                attempt_number=attempt,
                max_retries=state["max_retries_per_agent"],
                retryable=exc.retryable,
                step_count_after_attempt=step_num,
                max_steps=max_steps,
            )
            update = self._fail_state(
                state,
                exc,
                node_name=node_name,
                agent_id=agent.agent_id,
                attempt_number=attempt,
                allow_retry=should_retry,
                next_step=step_num,
            )
            update["attempt_counts"] = attempt_counts
            return update
        except Exception as exc:
            wrapped = MarketPilotError(
                f"Unexpected error in agent '{agent.agent_id}': {type(exc).__name__}.",
                code="UNEXPECTED_AGENT_ERROR",
                retryable=False,
            )
            update = self._fail_state(
                state,
                wrapped,
                node_name=node_name,
                agent_id=agent.agent_id,
                attempt_number=attempt,
                allow_retry=False,
                next_step=step_num,
            )
            update["attempt_counts"] = attempt_counts
            return update

        trace = list(state.get("execution_trace", []))
        trace.append(
            ExecutionStepRecord(
                step_number=step_num,
                node_name=node_name,
                agent_id=agent.agent_id,
                attempt_number=attempt,
                status="completed",
                latency_ms=output.latency_ms,
                input_tokens=output.input_tokens,
                output_tokens=output.output_tokens,
                is_simulated=output.is_simulated,
            )
        )
        logger.info(
            "Agent step completed",
            extra={
                "workflow_run_id": state["workflow_run_id"],
                "agent_id": agent.agent_id,
                "attempt": attempt,
                "input_tokens": output.input_tokens,
                "output_tokens": output.output_tokens,
                "is_simulated": output.is_simulated,
            },
        )
        return {
            output_key: output,
            "attempt_counts": attempt_counts,
            "step_count": step_num,
            "pending_retry_node": None,
            "last_error": None,
            "execution_trace": trace,
        }

    async def _market_research_node(self, state: WorkflowState) -> dict[str, Any]:
        agent_input = MarketResearchInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
        )
        return await self._execute_agent_step(
            state,
            node_name="market_research",
            output_key="research_output",
            output_model=MarketResearchOutput,
            agent=self._market_research_agent,
            agent_input=agent_input,
        )

    async def _audience_persona_node(self, state: WorkflowState) -> dict[str, Any]:
        research_output = state.get("research_output")
        if research_output is None:
            return self._fail_state(
                state,
                ValidationFailureError(
                    "Audience Persona requires a completed Market Research report.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="audience_persona",
                agent_id=self._audience_persona_agent.agent_id,
            )
        agent_input = AudiencePersonaInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            research_report=research_output.payload,
        )
        return await self._execute_agent_step(
            state,
            node_name="audience_persona",
            output_key="audience_output",
            output_model=AudiencePersonaOutput,
            agent=self._audience_persona_agent,
            agent_input=agent_input,
            input_artifact_ids=(research_output.artifact_id,),
        )

    async def _seo_keyword_node(self, state: WorkflowState) -> dict[str, Any]:
        research_output = state.get("research_output")
        if research_output is None:
            return self._fail_state(
                state,
                ValidationFailureError(
                    "SEO Keyword Agent requires a completed Market Research report.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="seo_keyword",
                agent_id=self._seo_keyword_agent.agent_id,
            )
        audience_output = state.get("audience_output")
        input_ids = [research_output.artifact_id]
        if audience_output is not None:
            input_ids.append(audience_output.artifact_id)
        agent_input = SeoKeywordInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            research_report=research_output.payload,
            audience_report=audience_output.payload if audience_output else None,
        )
        return await self._execute_agent_step(
            state,
            node_name="seo_keyword",
            output_key="seo_output",
            output_model=SeoKeywordOutput,
            agent=self._seo_keyword_agent,
            agent_input=agent_input,
            input_artifact_ids=tuple(input_ids),
        )

    async def _campaign_strategy_node(self, state: WorkflowState) -> dict[str, Any]:
        research_output = state.get("research_output")
        audience_output = state.get("audience_output")
        seo_output = state.get("seo_output")
        intent = state.get("workflow_intent")
        if research_output is None and intent != WorkflowIntent.CHANNEL_PREPARATION:
            return self._fail_state(
                state,
                ValidationFailureError(
                    "Campaign Strategy requires a completed Market Research report.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="campaign_strategy",
                agent_id=self._campaign_strategy_agent.agent_id,
            )
        input_ids = [
            out.artifact_id
            for out in (research_output, audience_output, seo_output)
            if out is not None
        ]
        agent_input = CampaignStrategyInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            research_report=research_output.payload if research_output else None,
            audience_report=audience_output.payload if audience_output else None,
            seo_plan=seo_output.payload if seo_output else None,
        )
        return await self._execute_agent_step(
            state,
            node_name="campaign_strategy",
            output_key="strategy_output",
            output_model=CampaignStrategyOutput,
            agent=self._campaign_strategy_agent,
            agent_input=agent_input,
            input_artifact_ids=tuple(input_ids),
        )

    async def _content_copywriting_node(self, state: WorkflowState) -> dict[str, Any]:
        research_output = state.get("research_output")
        strategy_output = state.get("strategy_output")
        intent = state.get("workflow_intent")
        if strategy_output is None or (
            research_output is None and intent != WorkflowIntent.CHANNEL_PREPARATION
        ):
            return self._fail_state(
                state,
                ValidationFailureError(
                    "Content & Copywriting requires completed upstream strategy output.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="content_copywriting",
                agent_id=self._content_copywriting_agent.agent_id,
            )
        input_ids = [out.artifact_id for out in (research_output, strategy_output) if out]
        agent_input = ContentCopywritingInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            research_report=research_output.payload if research_output else None,
            strategy_brief=strategy_output.payload,
        )
        return await self._execute_agent_step(
            state,
            node_name="content_copywriting",
            output_key="copywriting_output",
            output_model=ContentCopywritingOutput,
            agent=self._content_copywriting_agent,
            agent_input=agent_input,
            input_artifact_ids=tuple(input_ids),
        )

    async def _creative_direction_node(self, state: WorkflowState) -> dict[str, Any]:
        strategy_output = state.get("strategy_output")
        if strategy_output is None:
            return self._fail_state(
                state,
                ValidationFailureError(
                    "Creative Direction requires a completed Campaign Strategy brief.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="creative_direction",
                agent_id=self._creative_direction_agent.agent_id,
            )
        copy_output = state.get("copywriting_output")
        input_ids = [out.artifact_id for out in (strategy_output, copy_output) if out]
        agent_input = CreativeDirectionInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            strategy_brief=strategy_output.payload,
            content_package=copy_output.payload if copy_output else None,
        )
        return await self._execute_agent_step(
            state,
            node_name="creative_direction",
            output_key="creative_output",
            output_model=CreativeDirectionOutput,
            agent=self._creative_direction_agent,
            agent_input=agent_input,
            input_artifact_ids=tuple(input_ids),
        )

    async def _social_media_node(self, state: WorkflowState) -> dict[str, Any]:
        strategy_output = state.get("strategy_output")
        if strategy_output is None:
            return self._fail_state(
                state,
                ValidationFailureError(
                    "Social Media requires a completed Campaign Strategy brief.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="social_media",
                agent_id=self._social_media_agent.agent_id,
            )
        copy_output = state.get("copywriting_output")
        creative_output = state.get("creative_output")
        input_ids = [
            out.artifact_id for out in (strategy_output, copy_output, creative_output) if out
        ]
        agent_input = SocialMediaInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            strategy_brief=strategy_output.payload,
            content_package=copy_output.payload if copy_output else None,
            creative_brief=creative_output.payload if creative_output else None,
        )
        return await self._execute_agent_step(
            state,
            node_name="social_media",
            output_key="social_output",
            output_model=SocialMediaOutput,
            agent=self._social_media_agent,
            agent_input=agent_input,
            input_artifact_ids=tuple(input_ids),
        )

    async def _email_marketing_node(self, state: WorkflowState) -> dict[str, Any]:
        strategy_output = state.get("strategy_output")
        if strategy_output is None:
            return self._fail_state(
                state,
                ValidationFailureError(
                    "Email Marketing requires a completed Campaign Strategy brief.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="email_marketing",
                agent_id=self._email_marketing_agent.agent_id,
            )
        copy_output = state.get("copywriting_output")
        audience_output = state.get("audience_output")
        input_ids = [
            out.artifact_id for out in (strategy_output, copy_output, audience_output) if out
        ]
        agent_input = EmailMarketingInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            strategy_brief=strategy_output.payload,
            content_package=copy_output.payload if copy_output else None,
            audience_report=audience_output.payload if audience_output else None,
        )
        return await self._execute_agent_step(
            state,
            node_name="email_marketing",
            output_key="email_output",
            output_model=EmailMarketingOutput,
            agent=self._email_marketing_agent,
            agent_input=agent_input,
            input_artifact_ids=tuple(input_ids),
        )

    async def _brand_safety_node(self, state: WorkflowState) -> dict[str, Any]:
        copy_output = state.get("copywriting_output")
        social_output = state.get("social_output")
        email_output = state.get("email_output")
        creative_output = state.get("creative_output")
        input_ids = [
            out.artifact_id
            for out in (copy_output, social_output, email_output, creative_output)
            if out is not None
        ]
        agent_input = BrandSafetyReviewInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            content_package=copy_output.payload if copy_output else None,
            social_plan=social_output.payload if social_output else None,
            email_plan=email_output.payload if email_output else None,
            creative_brief=creative_output.payload if creative_output else None,
        )
        return await self._execute_agent_step(
            state,
            node_name="brand_safety",
            output_key="brand_safety_output",
            output_model=BrandSafetyReviewOutput,
            agent=self._brand_safety_agent,
            agent_input=agent_input,
            input_artifact_ids=tuple(input_ids),
        )

    async def _analytics_optimization_node(self, state: WorkflowState) -> dict[str, Any]:
        strategy_output = state.get("strategy_output")
        input_ids = (strategy_output.artifact_id,) if strategy_output is not None else ()
        agent_input = AnalyticsOptimizationInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            strategy_brief=strategy_output.payload if strategy_output else None,
            simulated_metrics=tuple(state.get("simulated_metrics", [])),
        )
        return await self._execute_agent_step(
            state,
            node_name="analytics_optimization",
            output_key="analytics_output",
            output_model=AnalyticsOptimizationOutput,
            agent=self._analytics_optimization_agent,
            agent_input=agent_input,
            input_artifact_ids=input_ids,
        )

    def _build_final_output(
        self,
        state: WorkflowState,
        *,
        status: WorkflowStatus,
    ) -> FinalWorkflowOutput:
        input_tokens, output_tokens, total_cost = _sum_usage(state)
        risk_flags, risk_flags_by_agent = _collect_risk_flags(state)
        warnings = list(state.get("warnings", []))
        if status == WorkflowStatus.COMPLETED and not state.get("include_copywriting", True):
            warnings.append("Content & Copywriting step skipped (include_copywriting=False).")

        research = state.get("research_output")
        audience = state.get("audience_output")
        seo = state.get("seo_output")
        strategy = state.get("strategy_output")
        copywriting = state.get("copywriting_output")
        creative = state.get("creative_output")
        social = state.get("social_output")
        email = state.get("email_output")
        brand_safety = state.get("brand_safety_output")
        analytics = state.get("analytics_output")

        return FinalWorkflowOutput(
            workflow_run_id=state["workflow_run_id"],
            correlation_id=state["correlation_id"],
            intent=state.get("workflow_intent"),
            status=status,
            workspace_mode=state["tenant_context"].workspace_mode,
            is_simulated=state.get("is_simulated", True),
            brand_name=state["business_profile"].brand_name,
            campaign_goal=state["campaign_request"].campaign_goal,
            research_report=research.payload if research else None,
            audience_report=audience.payload if audience else None,
            seo_plan=seo.payload if seo else None,
            strategy_brief=strategy.payload if strategy else None,
            content_package=copywriting.payload if copywriting else None,
            creative_brief=creative.payload if creative else None,
            social_plan=social.payload if social else None,
            email_plan=email.payload if email else None,
            brand_safety_report=brand_safety.payload if brand_safety else None,
            analytics_report=analytics.payload if analytics else None,
            requires_approval=_requires_approval(state),
            warnings=tuple(warnings),
            risk_flags=risk_flags,
            risk_flags_by_agent=risk_flags_by_agent,
            error=state.get("last_error"),
            total_input_tokens=input_tokens,
            total_output_tokens=output_tokens,
            total_estimated_cost_usd=total_cost,
            step_count=state.get("step_count", 0),
            execution_trace=tuple(state.get("execution_trace", [])),
        )

    async def _finalize_success_node(self, state: WorkflowState) -> dict[str, Any]:
        final_output = self._build_final_output(state, status=WorkflowStatus.COMPLETED)
        return {"status": WorkflowStatus.COMPLETED, "final_output": final_output}

    async def _finalize_failure_node(self, state: WorkflowState) -> dict[str, Any]:
        terminal = state.get("status", WorkflowStatus.FAILED)
        if terminal != WorkflowStatus.CANCELLED:
            terminal = WorkflowStatus.FAILED
        final_output = self._build_final_output(state, status=terminal)
        return {"status": terminal, "final_output": final_output}

    def _route_after_intake(self, state: WorkflowState) -> str:
        if state.get("last_error") is not None:
            return "finalize_failure"
        seq = state.get("planned_agent_sequence") or ["market_research"]
        return seq[0]

    def _route_after_agent(self, state: WorkflowState, *, node_name: str) -> str:
        if state.get("pending_retry_node") == node_name:
            return node_name
        if state.get("last_error") is not None:
            return "finalize_failure"
        seq = state.get("planned_agent_sequence") or []
        try:
            idx = seq.index(node_name)
        except ValueError:
            return "finalize_failure"
        if idx + 1 < len(seq):
            return seq[idx + 1]
        return "finalize_success"

    async def run(
        self,
        workflow_input: WorkflowInput,
        *,
        workflow_run_id: str | None = None,
        thread_id: str | None = None,
    ) -> FinalWorkflowOutput:
        """Execute the orchestrated campaign workflow safely and return final output."""
        run_id = workflow_run_id or _derive_workflow_run_id(workflow_input)
        resolved_thread_id: str | None = None
        if thread_id is not None:
            validate_tenant_thread_id(
                thread_id,
                workflow_input.tenant_context,
                expected_kind="workflow",
            )
            resolved_thread_id = thread_id
        elif self._checkpointer is not None:
            resolved_thread_id = build_tenant_thread_id(
                workflow_input.tenant_context,
                "workflow",
                run_id,
            )

        planned_seq = _resolve_agent_sequence(workflow_input)
        token = set_correlation_id(workflow_input.correlation_id)

        initial_state: WorkflowState = {
            "workflow_run_id": run_id,
            "correlation_id": workflow_input.correlation_id,
            "workflow_intent": workflow_input.workflow_intent,
            "planned_agent_sequence": planned_seq,
            "tenant_context": workflow_input.tenant_context,
            "business_profile": workflow_input.business_profile,
            "campaign_request": workflow_input.campaign_request,
            "simulated_metrics": list(workflow_input.simulated_metrics),
            "include_copywriting": workflow_input.include_copywriting,
            "kill_switch_active": workflow_input.kill_switch_active,
            "max_retries_per_agent": workflow_input.max_retries_per_agent,
            "max_agent_steps": workflow_input.max_agent_steps,
            "status": WorkflowStatus.QUEUED,
            "is_simulated": workflow_input.tenant_context.is_demo,
            "step_count": 0,
            "attempt_counts": {},
            "research_output": None,
            "audience_output": None,
            "seo_output": None,
            "strategy_output": None,
            "copywriting_output": None,
            "creative_output": None,
            "social_output": None,
            "email_output": None,
            "brand_safety_output": None,
            "analytics_output": None,
            "pending_retry_node": None,
            "last_error": None,
            "warnings": [],
            "execution_trace": [],
            "final_output": None,
        }

        recursion_limit = max(36, workflow_input.max_agent_steps * 2 + 12)
        config: dict[str, Any] = {"recursion_limit": recursion_limit}
        if resolved_thread_id is not None:
            config["configurable"] = {"thread_id": resolved_thread_id}
            config["metadata"] = build_checkpoint_tenant_metadata(
                workflow_input.tenant_context,
                kind="workflow",
            )
        try:
            final_state = await self._graph.ainvoke(
                initial_state,
                config=config,
            )
        finally:
            reset_correlation_id(token)

        final_output: FinalWorkflowOutput | None = final_state.get("final_output")
        if final_output is None:
            raise MarketPilotError(
                "Orchestrator terminated without producing a FinalWorkflowOutput.",
                code="ORCHESTRATOR_EMPTY_RESULT",
            )
        return final_output
