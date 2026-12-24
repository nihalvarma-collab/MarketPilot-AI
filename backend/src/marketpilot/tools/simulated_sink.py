"""Safe Demo Mode simulated sink for social posts, emails, and analytics.

Never performs network requests, spends money, or touches external services.
Every recorded action requires passing ToolPolicyEngine checks first.
"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.core.errors import AuthorizationError
from marketpilot.core.tenant import WorkspaceMode
from marketpilot.tools.policy import (
    ApprovalRecord,
    ToolExecutionRequest,
    ToolPolicyEngine,
    build_default_tool_policy_engine,
)

SimulatedActionType = Literal["social_post", "email_send", "analytics_event"]


class SimulatedActionRecord(BaseModel):
    """Immutable record of a simulated Demo Mode action."""

    model_config = ConfigDict(frozen=True)

    simulated_action_id: str = Field(min_length=1)
    idempotency_key: str | None = None
    action_type: SimulatedActionType
    tool_name: str
    agent_id: str
    workspace_id: str
    payload_sha256: str
    payload: dict[str, Any]
    is_simulated: Literal[True] = True
    external_network_called: Literal[False] = False
    note: str = "SIMULATED — Demo Mode only; no external action performed."


class SimulatedExecutionSink:
    """In-memory sink simulating external marketing actions safely in Demo Mode."""

    def __init__(self, policy_engine: ToolPolicyEngine | None = None) -> None:
        self._policy_engine = (
            policy_engine if policy_engine is not None else build_default_tool_policy_engine()
        )
        self._records: list[SimulatedActionRecord] = []
        self._by_idempotency_key: dict[str, SimulatedActionRecord] = {}

    def _execute(
        self,
        *,
        action_type: SimulatedActionType,
        request: ToolExecutionRequest,
        idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> SimulatedActionRecord:
        if request.tenant_context.workspace_mode != WorkspaceMode.DEMO:
            raise AuthorizationError(
                "SimulatedExecutionSink can only be used inside WorkspaceMode.DEMO.",
                code="SIMULATED_SINK_REAL_WORKSPACE_FORBIDDEN",
            )

        decision = self._policy_engine.evaluate(request, now=now)

        if idempotency_key is not None and idempotency_key in self._by_idempotency_key:
            return self._by_idempotency_key[idempotency_key]

        action_id = (
            f"sim_{action_type}_{len(self._records) + 1:04d}"
            if idempotency_key is None
            else f"sim_{idempotency_key}"
        )
        record = SimulatedActionRecord(
            simulated_action_id=action_id,
            idempotency_key=idempotency_key,
            action_type=action_type,
            tool_name=request.tool_name,
            agent_id=request.agent_id,
            workspace_id=str(request.tenant_context.workspace_id),
            payload_sha256=decision.payload_sha256,
            payload=dict(request.payload),
        )
        self._records.append(record)
        if idempotency_key is not None:
            self._by_idempotency_key[idempotency_key] = record
        return record

    def publish_social_post(
        self,
        request: ToolExecutionRequest,
        *,
        idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> SimulatedActionRecord:
        """Record a simulated social post after policy and approval checks pass."""
        return self._execute(
            action_type="social_post",
            request=request,
            idempotency_key=idempotency_key,
            now=now,
        )

    def send_email(
        self,
        request: ToolExecutionRequest,
        *,
        idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> SimulatedActionRecord:
        """Record a simulated email send after policy and approval checks pass."""
        return self._execute(
            action_type="email_send",
            request=request,
            idempotency_key=idempotency_key,
            now=now,
        )

    def record_analytics_event(
        self,
        request: ToolExecutionRequest,
        *,
        idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> SimulatedActionRecord:
        """Record a simulated analytics event after policy checks pass."""
        return self._execute(
            action_type="analytics_event",
            request=request,
            idempotency_key=idempotency_key,
            now=now,
        )

    def execute_approved_action(
        self,
        *,
        action_type: SimulatedActionType,
        request: ToolExecutionRequest,
        approval: ApprovalRecord,
        idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> SimulatedActionRecord:
        """Convenience wrapper attaching an ApprovalRecord to a ToolExecutionRequest."""
        approved_request = request.model_copy(update={"approval": approval})
        return self._execute(
            action_type=action_type,
            request=approved_request,
            idempotency_key=idempotency_key,
            now=now,
        )

    def list_records(self) -> tuple[SimulatedActionRecord, ...]:
        """Return an immutable snapshot of recorded simulated actions."""
        return tuple(self._records)
