"""LangGraph interrupt-based human approval pause/resume stub (Demo Mode only).

Persistence limitation:
    This stub uses LangGraph's ``InMemorySaver`` checkpointer for offline tests
    and local demos. Checkpoints live strictly in Python process memory—they are
    lost on restart and are NOT shared across multiple server workers. Phase 6
    replaces this with PostgreSQL persistence (``langgraph-checkpoint-postgres``
    plus the ``approvals`` table).

Safety invariant:
    No action ever executes inside ``prepare_action`` or before ``interrupt()``
    returns a verified, unexpired, payload-hash-bound approval from an authorized
    role.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field

from marketpilot.core.errors import (
    AuthorizationError,
    ConfigurationError,
    MarketPilotError,
    NotFoundError,
)
from marketpilot.core.tenant import ROLE_PERMISSIONS, Permission, Role, TenantContext
from marketpilot.orchestration.checkpointer import (
    build_checkpoint_tenant_metadata,
    create_in_memory_checkpointer,
    validate_tenant_thread_id,
    verify_checkpoint_tenant_context,
)
from marketpilot.orchestration.guards import check_kill_switch
from marketpilot.tools.policy import (
    ApprovalRecord,
    ToolExecutionRequest,
    compute_payload_sha256,
)
from marketpilot.tools.simulated_sink import (
    SimulatedActionRecord,
    SimulatedActionType,
    SimulatedExecutionSink,
)

ApprovalFlowStatus = Literal[
    "awaiting_approval",
    "executed_simulated",
    "rejected",
    "denied",
    "expired",
    "cancelled",
]


class ApprovalDecisionInput(BaseModel):
    """Human decision payload supplied when resuming an interrupted approval flow."""

    model_config = ConfigDict(frozen=True)

    decision: Literal["approved", "rejected"]
    decider_role: Role
    expected_payload_sha256: str = Field(min_length=64, max_length=64)
    approval_id: str = Field(default="appr_demo_0001", min_length=1, max_length=128)
    notes: str = ""
    decided_at: datetime | None = None


class ApprovalFlowResult(BaseModel):
    """Result returned after starting (pausing) or resuming the approval graph."""

    model_config = ConfigDict(frozen=True)

    thread_id: str
    status: ApprovalFlowStatus
    paused: bool
    approval_request: dict[str, Any] | None = None
    executed_record: SimulatedActionRecord | None = None
    error_code: str | None = None
    error_message: str | None = None
    decision_notes: str = ""


class ApprovalGraphState(TypedDict, total=False):
    thread_id: str
    tenant_context: TenantContext
    action_type: SimulatedActionType
    tool_name: str
    agent_id: str
    payload: dict[str, Any]
    payload_sha256: str
    expires_at: str
    idempotency_key: str | None
    global_kill_switch: bool
    workspace_kill_switch: bool
    approval_record: ApprovalRecord | None
    decided_at: str | None
    status: ApprovalFlowStatus
    decision_notes: str
    executed_record: SimulatedActionRecord | None
    error_code: str | None
    error_message: str | None


class ApprovalWorkflowStub:
    """Pause/resume LangGraph workflow gating simulated actions behind approval."""

    def __init__(
        self,
        *,
        sink: SimulatedExecutionSink,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self._sink = sink
        self._checkpointer = (
            checkpointer if checkpointer is not None else create_in_memory_checkpointer()
        )
        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        builder = StateGraph(ApprovalGraphState)
        builder.add_node("prepare_action", self._prepare_action)
        builder.add_node("human_approval_gate", self._human_approval_gate)
        builder.add_node("execute_simulated_action", self._execute_simulated_action)
        builder.add_node("record_non_execution", self._record_non_execution)

        builder.add_edge(START, "prepare_action")
        builder.add_conditional_edges(
            "prepare_action",
            self._route_after_prepare,
            {
                "human_approval_gate": "human_approval_gate",
                "record_non_execution": "record_non_execution",
            },
        )
        builder.add_conditional_edges(
            "human_approval_gate",
            self._route_after_gate,
            {
                "execute_simulated_action": "execute_simulated_action",
                "record_non_execution": "record_non_execution",
            },
        )
        builder.add_edge("execute_simulated_action", END)
        builder.add_edge("record_non_execution", END)

        return builder.compile(checkpointer=self._checkpointer)

    def _prepare_action(self, state: ApprovalGraphState) -> dict[str, Any]:
        try:
            check_kill_switch(
                global_kill_switch=state.get("global_kill_switch", False),
                workspace_kill_switch=state.get("workspace_kill_switch", False),
            )
            state["tenant_context"].require_permission(Permission.RUN_CAMPAIGNS)
        except MarketPilotError as exc:
            status: ApprovalFlowStatus = (
                "cancelled" if exc.code == "KILL_SWITCH_ACTIVE" else "denied"
            )
            return {
                "status": status,
                "error_code": exc.code,
                "error_message": exc.message,
                "executed_record": None,
            }

        payload_hash = compute_payload_sha256(state["payload"])
        return {
            "payload_sha256": payload_hash,
            "status": "awaiting_approval",
            "error_code": None,
            "error_message": None,
            "executed_record": None,
        }

    def _human_approval_gate(self, state: ApprovalGraphState) -> dict[str, Any]:
        """Pause graph execution with interrupt() — strictly side-effect free."""
        raw_decision = interrupt(
            {
                "thread_id": state["thread_id"],
                "action_type": state["action_type"],
                "tool_name": state["tool_name"],
                "agent_id": state["agent_id"],
                "payload_sha256": state["payload_sha256"],
                "expires_at": state["expires_at"],
                "is_simulated": True,
                "instructions": (
                    "Review payload and resume with Command(resume=ApprovalDecisionInput dict)."
                ),
            }
        )
        decision = ApprovalDecisionInput.model_validate(raw_decision)
        decided_at = decision.decided_at if decision.decided_at else datetime.now(tz=UTC)
        expires_at = datetime.fromisoformat(state["expires_at"])

        try:
            check_kill_switch(
                global_kill_switch=state.get("global_kill_switch", False),
                workspace_kill_switch=state.get("workspace_kill_switch", False),
            )
        except MarketPilotError as exc:
            return {
                "status": "cancelled",
                "error_code": exc.code,
                "error_message": exc.message,
                "decision_notes": decision.notes,
                "approval_record": None,
            }

        if decision.decision == "rejected":
            return {
                "status": "rejected",
                "decision_notes": decision.notes,
                "error_code": None,
                "error_message": "Human reviewer rejected the action.",
                "approval_record": None,
            }

        if Permission.APPROVE_ACTIONS not in ROLE_PERMISSIONS[decision.decider_role]:
            err = AuthorizationError(
                f"Role '{decision.decider_role.value}' cannot approve actions.",
                code="APPROVER_PERMISSION_REQUIRED",
            )
            return {
                "status": "denied",
                "decision_notes": decision.notes,
                "error_code": err.code,
                "error_message": err.message,
                "approval_record": None,
            }

        if decided_at >= expires_at:
            return {
                "status": "expired",
                "decision_notes": decision.notes,
                "error_code": "APPROVAL_EXPIRED",
                "error_message": "Approval window expired before decision was submitted.",
                "approval_record": None,
            }

        if decision.expected_payload_sha256 != state["payload_sha256"]:
            return {
                "status": "denied",
                "decision_notes": decision.notes,
                "error_code": "APPROVAL_PAYLOAD_MISMATCH",
                "error_message": "Payload hash does not match the version pending approval.",
                "approval_record": None,
            }

        approval_record = ApprovalRecord(
            approval_id=decision.approval_id,
            status="approved",
            payload_sha256=decision.expected_payload_sha256,
            decided_by_role=decision.decider_role,
            expires_at=expires_at,
            is_simulated=True,
        )
        return {
            "status": "awaiting_approval",
            "approval_record": approval_record,
            "decided_at": decided_at.isoformat(),
            "decision_notes": decision.notes,
            "error_code": None,
            "error_message": None,
        }

    def _execute_simulated_action(self, state: ApprovalGraphState) -> dict[str, Any]:
        approval_record = state.get("approval_record")
        if approval_record is None:
            return {
                "status": "denied",
                "error_code": "APPROVAL_REQUIRED",
                "error_message": "Refused to execute without a verified ApprovalRecord.",
                "executed_record": None,
            }

        request = ToolExecutionRequest(
            tool_name=state["tool_name"],
            agent_id=state["agent_id"],
            tenant_context=state["tenant_context"],
            payload=state["payload"],
            global_kill_switch=state.get("global_kill_switch", False),
            workspace_kill_switch=state.get("workspace_kill_switch", False),
            approval=approval_record,
        )
        eval_now = (
            datetime.fromisoformat(state["decided_at"])
            if state.get("decided_at")
            else None
        )
        try:
            record = self._sink.execute_approved_action(
                action_type=state["action_type"],
                request=request,
                approval=approval_record,
                idempotency_key=state.get("idempotency_key"),
                now=eval_now,
            )
        except MarketPilotError as exc:
            return {
                "status": "denied",
                "error_code": exc.code,
                "error_message": exc.message,
                "executed_record": None,
            }

        return {
            "status": "executed_simulated",
            "executed_record": record,
            "error_code": None,
            "error_message": None,
        }

    def _record_non_execution(self, state: ApprovalGraphState) -> dict[str, Any]:
        return {"executed_record": None}

    def _route_after_prepare(self, state: ApprovalGraphState) -> str:
        if state.get("status") != "awaiting_approval":
            return "record_non_execution"
        return "human_approval_gate"

    def _route_after_gate(self, state: ApprovalGraphState) -> str:
        if state.get("approval_record") is not None:
            return "execute_simulated_action"
        return "record_non_execution"

    def _to_result(self, thread_id: str, raw_state: dict[str, Any]) -> ApprovalFlowResult:
        interrupts = raw_state.get("__interrupt__")
        if interrupts:
            first_interrupt = interrupts[0]
            approval_payload = getattr(first_interrupt, "value", first_interrupt)
            return ApprovalFlowResult(
                thread_id=thread_id,
                status="awaiting_approval",
                paused=True,
                approval_request=dict(approval_payload),
                executed_record=None,
            )

        return ApprovalFlowResult(
            thread_id=thread_id,
            status=raw_state.get("status", "denied"),
            paused=False,
            executed_record=raw_state.get("executed_record"),
            error_code=raw_state.get("error_code"),
            error_message=raw_state.get("error_message"),
            decision_notes=raw_state.get("decision_notes", ""),
        )

    def _prepare_start_inputs(
        self,
        *,
        thread_id: str,
        tenant_context: TenantContext,
        action_type: SimulatedActionType,
        tool_name: str,
        agent_id: str,
        payload: dict[str, Any],
        expires_at: datetime | None = None,
        idempotency_key: str | None = None,
        global_kill_switch: bool = False,
        workspace_kill_switch: bool = False,
    ) -> tuple[ApprovalGraphState, dict[str, Any]]:
        if not isinstance(tenant_context, TenantContext):
            raise ConfigurationError(
                "A verified TenantContext is required to start an approval workflow.",
                code="TENANT_CONTEXT_REQUIRED",
            )
        validate_tenant_thread_id(thread_id, tenant_context, expected_kind="approval")
        expiry = (
            expires_at
            if expires_at is not None
            else datetime.now(tz=UTC) + timedelta(hours=72)
        )
        initial_state: ApprovalGraphState = {
            "thread_id": thread_id,
            "tenant_context": tenant_context,
            "action_type": action_type,
            "tool_name": tool_name,
            "agent_id": agent_id,
            "payload": dict(payload),
            "expires_at": expiry.isoformat(),
            "idempotency_key": idempotency_key,
            "global_kill_switch": global_kill_switch,
            "workspace_kill_switch": workspace_kill_switch,
        }
        config: dict[str, Any] = {
            "configurable": {"thread_id": thread_id},
            "metadata": build_checkpoint_tenant_metadata(tenant_context, kind="approval"),
        }
        return initial_state, config

    def _validate_resume_inputs(
        self,
        *,
        thread_id: str,
        tenant_context: TenantContext,
    ) -> dict[str, Any]:
        if not isinstance(tenant_context, TenantContext):
            raise ConfigurationError(
                "A verified TenantContext is required to resume an approval workflow.",
                code="TENANT_CONTEXT_REQUIRED",
            )
        validate_tenant_thread_id(thread_id, tenant_context, expected_kind="approval")
        return {"configurable": {"thread_id": thread_id}}

    def _authorize_resume_snapshot(
        self,
        *,
        thread_id: str,
        tenant_context: TenantContext,
        decision: ApprovalDecisionInput,
        snapshot: Any,
    ) -> None:
        if snapshot is None or not snapshot.values:
            raise NotFoundError(
                "Approval thread not found.",
                code="APPROVAL_THREAD_NOT_FOUND",
            )

        verify_checkpoint_tenant_context(
            thread_id=thread_id,
            caller_tenant=tenant_context,
            stored_values=snapshot.values,
            stored_metadata=snapshot.metadata,
            expected_kind="approval",
        )

        # Require caller role authorization before invoking Command(resume=...).
        if Permission.APPROVE_ACTIONS not in ROLE_PERMISSIONS[tenant_context.role]:
            raise AuthorizationError(
                f"Role '{tenant_context.role.value}' cannot approve or reject actions.",
                code="APPROVER_PERMISSION_REQUIRED",
            )
        if decision.decider_role != tenant_context.role:
            raise AuthorizationError(
                "Decision role does not match the caller's verified TenantContext role.",
                code="APPROVER_ROLE_MISMATCH",
            )

    def start(
        self,
        *,
        thread_id: str,
        tenant_context: TenantContext,
        action_type: SimulatedActionType,
        tool_name: str,
        agent_id: str,
        payload: dict[str, Any],
        expires_at: datetime | None = None,
        idempotency_key: str | None = None,
        global_kill_switch: bool = False,
        workspace_kill_switch: bool = False,
    ) -> ApprovalFlowResult:
        """Start the approval graph and pause cleanly before any action executes."""
        initial_state, config = self._prepare_start_inputs(
            thread_id=thread_id,
            tenant_context=tenant_context,
            action_type=action_type,
            tool_name=tool_name,
            agent_id=agent_id,
            payload=payload,
            expires_at=expires_at,
            idempotency_key=idempotency_key,
            global_kill_switch=global_kill_switch,
            workspace_kill_switch=workspace_kill_switch,
        )
        raw_state = self._graph.invoke(initial_state, config=config)
        return self._to_result(thread_id, raw_state)

    async def astart(
        self,
        *,
        thread_id: str,
        tenant_context: TenantContext,
        action_type: SimulatedActionType,
        tool_name: str,
        agent_id: str,
        payload: dict[str, Any],
        expires_at: datetime | None = None,
        idempotency_key: str | None = None,
        global_kill_switch: bool = False,
        workspace_kill_switch: bool = False,
    ) -> ApprovalFlowResult:
        """Async start matching ``AsyncPostgresSaver`` and ``InMemorySaver``."""
        initial_state, config = self._prepare_start_inputs(
            thread_id=thread_id,
            tenant_context=tenant_context,
            action_type=action_type,
            tool_name=tool_name,
            agent_id=agent_id,
            payload=payload,
            expires_at=expires_at,
            idempotency_key=idempotency_key,
            global_kill_switch=global_kill_switch,
            workspace_kill_switch=workspace_kill_switch,
        )
        raw_state = await self._graph.ainvoke(initial_state, config=config)
        return self._to_result(thread_id, raw_state)

    def resume(
        self,
        *,
        thread_id: str,
        tenant_context: TenantContext,
        decision: ApprovalDecisionInput,
    ) -> ApprovalFlowResult:
        """Resume a paused approval thread after strict tenant and role verification."""
        config = self._validate_resume_inputs(
            thread_id=thread_id,
            tenant_context=tenant_context,
        )
        snapshot = self._graph.get_state(config)
        self._authorize_resume_snapshot(
            thread_id=thread_id,
            tenant_context=tenant_context,
            decision=decision,
            snapshot=snapshot,
        )
        resume_config = {
            **config,
            "metadata": build_checkpoint_tenant_metadata(tenant_context, kind="approval"),
        }
        raw_state = self._graph.invoke(
            Command(resume=decision.model_dump(mode="json")),
            config=resume_config,
        )
        return self._to_result(thread_id, raw_state)

    async def aresume(
        self,
        *,
        thread_id: str,
        tenant_context: TenantContext,
        decision: ApprovalDecisionInput,
    ) -> ApprovalFlowResult:
        """Async resume with identical fail-closed tenant and role verification."""
        config = self._validate_resume_inputs(
            thread_id=thread_id,
            tenant_context=tenant_context,
        )
        snapshot = await self._graph.aget_state(config)
        self._authorize_resume_snapshot(
            thread_id=thread_id,
            tenant_context=tenant_context,
            decision=decision,
            snapshot=snapshot,
        )
        resume_config = {
            **config,
            "metadata": build_checkpoint_tenant_metadata(tenant_context, kind="approval"),
        }
        raw_state = await self._graph.ainvoke(
            Command(resume=decision.model_dump(mode="json")),
            config=resume_config,
        )
        return self._to_result(thread_id, raw_state)
