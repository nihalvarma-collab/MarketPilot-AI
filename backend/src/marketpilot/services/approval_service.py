"""Approval request & crash-recoverable LangGraph resume service (Demo Mode only)."""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.agents import build_default_registry
from marketpilot.core.errors import (
    ApprovalPayloadMismatchError,
    ApprovalRequiredError,
    AuthorizationError,
    ConflictError,
    KillSwitchActiveError,
    NotFoundError,
    ValidationFailureError,
)
from marketpilot.core.tenant import Permission, TenantContext, WorkspaceMode
from marketpilot.db.models.assets_governance import Approval
from marketpilot.db.repositories import (
    ApprovalRepository,
    AuditLogRepository,
    ContentAssetRepository,
    WorkflowRunRepository,
    WorkspaceRepository,
)
from marketpilot.orchestration import (
    ApprovalDecisionInput,
    ApprovalFlowResult,
    ApprovalWorkflowStub,
    build_tenant_thread_id,
    validate_tenant_thread_id,
)
from marketpilot.tools.policy import build_default_tool_policy_engine, compute_payload_sha256
from marketpilot.tools.simulated_sink import SimulatedActionType, SimulatedExecutionSink


async def create_approval_request(
    session: AsyncSession,
    *,
    tenant: TenantContext,
    checkpointer: BaseCheckpointSaver[Any],
    sink: SimulatedExecutionSink,
    workflow_run_id: UUID,
    action_type: SimulatedActionType,
    tool_name: str,
    agent_id: str,
    payload: dict[str, Any],
    content_asset_id: UUID | None = None,
    idempotency_key: str | None = None,
    expires_in_hours: int = 72,
    correlation_id: str,
    now: datetime | None = None,
) -> tuple[Approval, bool]:
    """Pause an ApprovalWorkflowStub on the persistent checkpointer and record Approval row."""
    tenant.require_permission(Permission.RUN_CAMPAIGNS)
    wf_repo = WorkflowRunRepository(session, tenant)
    wf_run = await wf_repo.get_run(workflow_run_id)
    if wf_run is None:
        raise NotFoundError("Workflow run not found in workspace.", code="WORKFLOW_RUN_NOT_FOUND")

    workspace = await WorkspaceRepository(session).get_for_tenant(
        workspace_id=tenant.workspace_id,
        tenant=tenant,
    )
    if workspace is None:
        raise NotFoundError("Workspace not found.", code="WORKSPACE_NOT_FOUND")
    if workspace.kill_switch_active:
        raise KillSwitchActiveError(
            "Cannot request approval while workspace kill switch is active.",
            details={"scope": "workspace"},
        )

    # Fail closed before pausing: verify tool exists, is Demo-safe, and allowed for agent.
    registry = build_default_registry()
    policy_engine = build_default_tool_policy_engine(registry=registry)
    tool_def = policy_engine.get_tool(tool_name)
    if tenant.workspace_mode == WorkspaceMode.DEMO and (
        tool_def.is_external_side_effect or not tool_def.demo_allowed
    ):
        raise AuthorizationError(
            f"Real external tool '{tool_name}' is blocked in Demo Mode.",
            code="EXTERNAL_ACTION_BLOCKED_IN_DEMO",
            details={"tool_name": tool_name},
        )
    if not registry.is_tool_allowed(agent_id, tool_name):
        raise AuthorizationError(
            f"Agent '{agent_id}' is not allowed to request tool '{tool_name}'.",
            code="TOOL_NOT_ALLOWED_FOR_AGENT",
            details={"agent_id": agent_id, "tool_name": tool_name},
        )

    asset_repo = ContentAssetRepository(session, tenant)
    asset = None
    if content_asset_id is not None:
        asset = await asset_repo.get_by_id(content_asset_id)
        if asset is None:
            raise NotFoundError(
                "Content asset not found in workspace.",
                code="CONTENT_ASSET_NOT_FOUND",
            )

    approval_repo = ApprovalRepository(session, tenant)
    if idempotency_key:
        existing = await approval_repo.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            return existing, False

    approval_uuid = uuid4()
    thread_id = build_tenant_thread_id(tenant, "approval", approval_uuid)
    current = now if now is not None else datetime.now(tz=UTC)
    expires_at = current + timedelta(hours=expires_in_hours)
    payload_sha256 = compute_payload_sha256(payload)
    sink_idem_key = idempotency_key or f"appr_{approval_uuid}"

    stub = ApprovalWorkflowStub(sink=sink, checkpointer=checkpointer)
    flow_result = await stub.astart(
        thread_id=thread_id,
        tenant_context=tenant,
        action_type=action_type,
        tool_name=tool_name,
        agent_id=agent_id,
        payload=payload,
        expires_at=expires_at,
        idempotency_key=sink_idem_key,
        workspace_kill_switch=workspace.kill_switch_active,
    )
    if not flow_result.paused:
        raise ConflictError(
            f"Approval workflow did not enter awaiting_approval (status={flow_result.status}).",
            code="APPROVAL_PAUSE_FAILED",
        )

    if asset is not None and asset.status == "draft":
        await asset_repo.transition_status(asset.id, new_status="pending_approval")

    approval = Approval(
        id=approval_uuid,
        organization_id=tenant.organization_id,
        workspace_id=tenant.workspace_id,
        workflow_run_id=workflow_run_id,
        content_asset_id=content_asset_id,
        checkpoint_thread_id=thread_id,
        idempotency_key=sink_idem_key,
        action_type=action_type,
        status="pending",
        payload_sha256=payload_sha256,
        requested_by_user_id=tenant.user_id,
        is_simulated=tenant.is_demo,
        expires_at=expires_at,
    )
    session.add(approval)
    await session.flush()

    await wf_repo.update_status(workflow_run_id, "awaiting_approval")
    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="approval_requested",
        target_type="approval",
        target_id=approval.id,
        correlation_id=correlation_id,
        metadata_json={
            "workflow_run_id": str(workflow_run_id),
            "action_type": action_type,
            "payload_sha256": payload_sha256,
            "checkpoint_thread_id": thread_id,
        },
    )
    return approval, True


async def decide_approval(
    session: AsyncSession,
    *,
    tenant: TenantContext,
    checkpointer: BaseCheckpointSaver[Any],
    sink: SimulatedExecutionSink,
    approval_id: UUID,
    decision: Literal["approved", "rejected"],
    expected_payload_sha256: str,
    notes: str = "",
    correlation_id: str,
    now: datetime | None = None,
) -> tuple[Approval, ApprovalFlowResult]:
    """Lock, verify, resume LangGraph, and persist an approval decision idempotently.

    Security invariants:
        - Uses ``SELECT ... FOR UPDATE`` to serialize concurrent approvals.
        - Derives ``decider_role`` exclusively from server-side ``tenant.role``.
        - Safe to retry if a process crashed between ``aresume()`` and DB commit:
          LangGraph ignores duplicate resume on completed threads and
          ``SimulatedExecutionSink`` deduplicates via ``idempotency_key``.
    """
    tenant.require_permission(Permission.APPROVE_ACTIONS)
    if decision not in ("approved", "rejected"):
        raise ValidationFailureError(
            "Decision must be 'approved' or 'rejected'.",
            code="INVALID_APPROVAL_DECISION",
            retryable=False,
        )

    approval_repo = ApprovalRepository(session, tenant)
    approval = await approval_repo.get_by_id(approval_id, for_update=True)
    if approval is None:
        raise NotFoundError("Approval not found in workspace.", code="APPROVAL_NOT_FOUND")

    if not approval.checkpoint_thread_id:
        raise ConflictError(
            "Approval record is missing its checkpoint thread binding.",
            code="APPROVAL_THREAD_MISSING",
        )
    validate_tenant_thread_id(
        approval.checkpoint_thread_id,
        tenant,
        expected_kind="approval",
    )

    wf_repo = WorkflowRunRepository(session, tenant)
    wf_run = await wf_repo.get_run(approval.workflow_run_id)
    if wf_run is None:
        raise NotFoundError("Linked workflow run not found.", code="WORKFLOW_RUN_NOT_FOUND")
    if wf_run.checkpoint_thread_id is not None:
        validate_tenant_thread_id(
            wf_run.checkpoint_thread_id,
            tenant,
            expected_kind="workflow",
        )

    # Idempotent replay if the exact same decision & payload hash were already committed.
    if approval.status in ("approved", "rejected"):
        if approval.status == decision and approval.payload_sha256 == expected_payload_sha256:
            replayed_status: Literal["executed_simulated", "rejected"] = (
                "executed_simulated" if decision == "approved" else "rejected"
            )
            return approval, ApprovalFlowResult(
                thread_id=approval.checkpoint_thread_id,
                status=replayed_status,
                paused=False,
                decision_notes=approval.decision_notes or "",
            )
        raise ApprovalRequiredError(
            f"Approval '{approval_id}' is already in status '{approval.status}'.",
            code="APPROVAL_NOT_PENDING",
        )

    if approval.status != "pending":
        raise ApprovalRequiredError(
            f"Approval '{approval_id}' is already in status '{approval.status}'.",
            code="APPROVAL_NOT_PENDING",
        )

    current = now if now is not None else datetime.now(tz=UTC)
    if approval.expires_at <= current:
        approval.status = "expired"
        await session.commit()
        raise ApprovalRequiredError(
            f"Approval '{approval_id}' has expired.",
            code="APPROVAL_EXPIRED",
        )

    if approval.payload_sha256 != expected_payload_sha256:
        raise ApprovalPayloadMismatchError(
            "Payload hash does not match the approval request.",
            details={"approval_id": str(approval_id)},
        )

    stub = ApprovalWorkflowStub(sink=sink, checkpointer=checkpointer)
    # Role is strictly derived from server-verified TenantContext — never client input.
    decision_input = ApprovalDecisionInput(
        decision=decision,
        decider_role=tenant.role,
        expected_payload_sha256=approval.payload_sha256,
        approval_id=str(approval.id),
        notes=notes,
        decided_at=current,
    )
    flow_result = await stub.aresume(
        thread_id=approval.checkpoint_thread_id,
        tenant_context=tenant,
        decision=decision_input,
    )

    audit_repo = AuditLogRepository(session, tenant)
    if flow_result.status == "expired":
        approval.status = "expired"
        await audit_repo.append(
            actor_type="user",
            actor_id=str(tenant.user_id),
            action="approval_expired",
            target_type="approval",
            target_id=approval.id,
            correlation_id=correlation_id,
        )
        await session.commit()
        raise ApprovalRequiredError(
            "Approval window expired before resume completed.",
            code="APPROVAL_EXPIRED",
        )

    if flow_result.status not in ("executed_simulated", "rejected"):
        raise ConflictError(
            f"Approval resume halted with status '{flow_result.status}'.",
            code=flow_result.error_code or "APPROVAL_RESUME_FAILED",
        )

    approval.status = decision
    approval.decided_by_user_id = tenant.user_id
    approval.decision_notes = notes
    approval.decided_at = current
    await session.flush()

    if approval.content_asset_id is not None:
        asset_repo = ContentAssetRepository(session, tenant)
        asset = await asset_repo.get_by_id(approval.content_asset_id)
        if asset is not None and asset.status == "pending_approval":
            if decision == "approved":
                await asset_repo.transition_status(asset.id, new_status="approved")
                await asset_repo.transition_status(asset.id, new_status="simulated_published")
            else:
                await asset_repo.transition_status(asset.id, new_status="rejected")

    remaining_pending = await approval_repo.list_for_workflow(
        approval.workflow_run_id,
        status="pending",
    )
    if not remaining_pending:
        await wf_repo.record_approval_outcome(
            approval.workflow_run_id,
            status="completed" if decision == "approved" else "cancelled",
        )
    await audit_repo.append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action=f"approval_{decision}",
        target_type="approval",
        target_id=approval.id,
        correlation_id=correlation_id,
        metadata_json={
            "workflow_run_id": str(approval.workflow_run_id),
            "flow_status": flow_result.status,
            "is_simulated": True,
            "external_network_called": False,
        },
    )
    return approval, flow_result
