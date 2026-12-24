"""LangGraph Master AI Orchestrator coordinating the 3 initial Phase 3 agents.

Workflow:
    intake -> market_research -> campaign_strategy -> [content_copywriting] -> finalize_success
                                                                            \\-> finalize_failure

All routing is bounded by ``max_retries_per_agent``, ``max_agent_steps``, and
LangGraph's ``recursion_limit`` so workflows can never loop indefinitely.
"""

import logging
from decimal import Decimal
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from marketpilot.agents import (
    AgentOutput,
    BaseAgent,
    CampaignStrategyAgent,
    CampaignStrategyInput,
    ContentCopywritingAgent,
    ContentCopywritingInput,
    MarketResearchAgent,
    MarketResearchInput,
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
from marketpilot.orchestration.state import (
    CampaignStrategyOutput,
    ContentCopywritingOutput,
    ExecutionStepRecord,
    FinalWorkflowOutput,
    MarketResearchOutput,
    WorkflowInput,
    WorkflowState,
    WorkflowStatus,
)

logger = logging.getLogger("marketpilot.orchestrator")


def _derive_workflow_run_id(workflow_input: WorkflowInput) -> str:
    """Return a deterministic run ID when a seed_key is provided."""
    if workflow_input.campaign_request.seed_key:
        return f"run_{workflow_input.campaign_request.seed_key}_{workflow_input.correlation_id}"
    return f"run_{uuid4().hex[:12]}"


def _collect_risk_flags(state: WorkflowState) -> tuple[str, ...]:
    flags: list[str] = []
    for key in ("research_output", "strategy_output", "copywriting_output"):
        output: AgentOutput[Any] | None = state.get(key)  # type: ignore[assignment]
        if output is not None:
            flags.extend(output.risk_flags)
    return tuple(flags)


def _sum_usage(state: WorkflowState) -> tuple[int, int, Decimal]:
    input_tokens = 0
    output_tokens = 0
    total_cost = Decimal("0.000000")
    for key in ("research_output", "strategy_output", "copywriting_output"):
        output: AgentOutput[Any] | None = state.get(key)  # type: ignore[assignment]
        if output is not None:
            input_tokens += output.input_tokens
            output_tokens += output.output_tokens
            total_cost += output.estimated_cost_usd
    return input_tokens, output_tokens, total_cost


def _requires_approval(state: WorkflowState) -> bool:
    for key in ("research_output", "strategy_output", "copywriting_output"):
        output: AgentOutput[Any] | None = state.get(key)  # type: ignore[assignment]
        if output is not None and output.requires_approval:
            return True
    return False


class MasterOrchestrator:
    """Coordinates Market Research, Campaign Strategy, and Content & Copywriting."""

    def __init__(
        self,
        llm_provider: LLMProvider,
        settings: Settings,
        *,
        market_research_agent: BaseAgent[Any, Any] | None = None,
        campaign_strategy_agent: BaseAgent[Any, Any] | None = None,
        content_copywriting_agent: BaseAgent[Any, Any] | None = None,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self._llm_provider = llm_provider
        self._settings = settings
        self._market_research_agent = market_research_agent or MarketResearchAgent()
        self._campaign_strategy_agent = campaign_strategy_agent or CampaignStrategyAgent()
        self._content_copywriting_agent = content_copywriting_agent or ContentCopywritingAgent()
        self._checkpointer = checkpointer
        self._graph = self._build_graph()

    def get_graph(self) -> Any:
        """Expose the compiled LangGraph for inspection and tests."""
        return self._graph

    def _build_graph(self) -> Any:
        builder = StateGraph(WorkflowState)

        builder.add_node("intake", self._intake_node)
        builder.add_node("market_research", self._market_research_node)
        builder.add_node("campaign_strategy", self._campaign_strategy_node)
        builder.add_node("content_copywriting", self._content_copywriting_node)
        builder.add_node("finalize_success", self._finalize_success_node)
        builder.add_node("finalize_failure", self._finalize_failure_node)

        builder.add_edge(START, "intake")
        builder.add_conditional_edges(
            "intake",
            self._route_after_intake,
            {
                "market_research": "market_research",
                "finalize_failure": "finalize_failure",
            },
        )
        builder.add_conditional_edges(
            "market_research",
            self._route_after_research,
            {
                "market_research": "market_research",
                "campaign_strategy": "campaign_strategy",
                "finalize_failure": "finalize_failure",
            },
        )
        builder.add_conditional_edges(
            "campaign_strategy",
            self._route_after_strategy,
            {
                "campaign_strategy": "campaign_strategy",
                "content_copywriting": "content_copywriting",
                "finalize_success": "finalize_success",
                "finalize_failure": "finalize_failure",
            },
        )
        builder.add_conditional_edges(
            "content_copywriting",
            self._route_after_copywriting,
            {
                "content_copywriting": "content_copywriting",
                "finalize_success": "finalize_success",
                "finalize_failure": "finalize_failure",
            },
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
            warnings.append("DEMO MODE: All research, budgets, and copy assets are simulated.")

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

    async def _campaign_strategy_node(self, state: WorkflowState) -> dict[str, Any]:
        research_output = state.get("research_output")
        if research_output is None:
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
        agent_input = CampaignStrategyInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            research_report=research_output.payload,
        )
        return await self._execute_agent_step(
            state,
            node_name="campaign_strategy",
            output_key="strategy_output",
            output_model=CampaignStrategyOutput,
            agent=self._campaign_strategy_agent,
            agent_input=agent_input,
            input_artifact_ids=(research_output.artifact_id,),
        )

    async def _content_copywriting_node(self, state: WorkflowState) -> dict[str, Any]:
        research_output = state.get("research_output")
        strategy_output = state.get("strategy_output")
        if research_output is None or strategy_output is None:
            return self._fail_state(
                state,
                ValidationFailureError(
                    "Content & Copywriting requires completed Research and Strategy outputs.",
                    code="MISSING_UPSTREAM_ARTIFACT",
                    retryable=False,
                ),
                node_name="content_copywriting",
                agent_id=self._content_copywriting_agent.agent_id,
            )
        agent_input = ContentCopywritingInput(
            business_profile=state["business_profile"],
            campaign_request=state["campaign_request"],
            research_report=research_output.payload,
            strategy_brief=strategy_output.payload,
        )
        return await self._execute_agent_step(
            state,
            node_name="content_copywriting",
            output_key="copywriting_output",
            output_model=ContentCopywritingOutput,
            agent=self._content_copywriting_agent,
            agent_input=agent_input,
            input_artifact_ids=(research_output.artifact_id, strategy_output.artifact_id),
        )

    def _build_final_output(
        self,
        state: WorkflowState,
        *,
        status: WorkflowStatus,
    ) -> FinalWorkflowOutput:
        input_tokens, output_tokens, total_cost = _sum_usage(state)
        warnings = list(state.get("warnings", []))
        if status == WorkflowStatus.COMPLETED and not state.get("include_copywriting", True):
            warnings.append("Content & Copywriting step skipped (include_copywriting=False).")

        research = state.get("research_output")
        strategy = state.get("strategy_output")
        copywriting = state.get("copywriting_output")
        return FinalWorkflowOutput(
            workflow_run_id=state["workflow_run_id"],
            correlation_id=state["correlation_id"],
            status=status,
            workspace_mode=state["tenant_context"].workspace_mode,
            is_simulated=state.get("is_simulated", True),
            brand_name=state["business_profile"].brand_name,
            campaign_goal=state["campaign_request"].campaign_goal,
            research_report=research.payload if research else None,
            strategy_brief=strategy.payload if strategy else None,
            content_package=copywriting.payload if copywriting else None,
            requires_approval=_requires_approval(state),
            warnings=tuple(warnings),
            risk_flags=_collect_risk_flags(state),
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
        return "market_research"

    def _route_after_research(self, state: WorkflowState) -> str:
        if state.get("pending_retry_node") == "market_research":
            return "market_research"
        if state.get("last_error") is not None:
            return "finalize_failure"
        return "campaign_strategy"

    def _route_after_strategy(self, state: WorkflowState) -> str:
        if state.get("pending_retry_node") == "campaign_strategy":
            return "campaign_strategy"
        if state.get("last_error") is not None:
            return "finalize_failure"
        if not state.get("include_copywriting", True):
            return "finalize_success"
        return "content_copywriting"

    def _route_after_copywriting(self, state: WorkflowState) -> str:
        if state.get("pending_retry_node") == "content_copywriting":
            return "content_copywriting"
        if state.get("last_error") is not None:
            return "finalize_failure"
        return "finalize_success"

    async def run(
        self,
        workflow_input: WorkflowInput,
        *,
        workflow_run_id: str | None = None,
        thread_id: str | None = None,
    ) -> FinalWorkflowOutput:
        """Execute the full orchestrated campaign workflow safely and return final output."""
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

        token = set_correlation_id(workflow_input.correlation_id)

        initial_state: WorkflowState = {
            "workflow_run_id": run_id,
            "correlation_id": workflow_input.correlation_id,
            "tenant_context": workflow_input.tenant_context,
            "business_profile": workflow_input.business_profile,
            "campaign_request": workflow_input.campaign_request,
            "include_copywriting": workflow_input.include_copywriting,
            "kill_switch_active": workflow_input.kill_switch_active,
            "max_retries_per_agent": workflow_input.max_retries_per_agent,
            "max_agent_steps": workflow_input.max_agent_steps,
            "status": WorkflowStatus.QUEUED,
            "is_simulated": workflow_input.tenant_context.is_demo,
            "step_count": 0,
            "attempt_counts": {},
            "research_output": None,
            "strategy_output": None,
            "copywriting_output": None,
            "pending_retry_node": None,
            "last_error": None,
            "warnings": [],
            "execution_trace": [],
            "final_output": None,
        }

        recursion_limit = workflow_input.max_agent_steps * 2 + 6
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
