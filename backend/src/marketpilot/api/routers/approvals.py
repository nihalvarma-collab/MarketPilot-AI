"""Human approval request, listing, and secure LangGraph resume decision endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status
from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import (
    get_checkpointer,
    get_db_session,
    get_simulated_sink,
    require_workspace_permission,
)
from marketpilot.api.schemas.approvals import (
    ApprovalCreateRequest,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalResponse,
)
from marketpilot.core.errors import NotFoundError
from marketpilot.core.logging import get_correlation_id
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.assets_governance import Approval
from marketpilot.db.repositories import ApprovalRepository
from marketpilot.services.approval_service import create_approval_request, decide_approval
from marketpilot.tools.simulated_sink import SimulatedExecutionSink

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["approvals"])


def _to_approval_response(a: Approval) -> ApprovalResponse:
    return ApprovalResponse(
        id=str(a.id),
        organization_id=str(a.organization_id),
        workspace_id=str(a.workspace_id),
        workflow_run_id=str(a.workflow_run_id),
        content_asset_id=str(a.content_asset_id) if a.content_asset_id else None,
        checkpoint_thread_id=a.checkpoint_thread_id,
        idempotency_key=a.idempotency_key,
        action_type=a.action_type,
        status=a.status,
        payload_sha256=a.payload_sha256,
        requested_by_user_id=str(a.requested_by_user_id) if a.requested_by_user_id else None,
        decided_by_user_id=str(a.decided_by_user_id) if a.decided_by_user_id else None,
        decision_notes=a.decision_notes,
        is_simulated=a.is_simulated,
        expires_at=a.expires_at,
        decided_at=a.decided_at,
        created_at=a.created_at,
    )


@router.post(
    "/workflows/{workflow_run_id}/approvals",
    response_model=ApprovalResponse,
    status_code=status.HTTP_201_CREATED,
)
async def request_approval(
    workflow_run_id: UUID,
    body: ApprovalCreateRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.RUN_CAMPAIGNS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    checkpointer: Annotated[BaseCheckpointSaver[Any], Depends(get_checkpointer)],
    sink: Annotated[SimulatedExecutionSink, Depends(get_simulated_sink)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> ApprovalResponse:
    approval, _created = await create_approval_request(
        session,
        tenant=tenant,
        checkpointer=checkpointer,
        sink=sink,
        workflow_run_id=workflow_run_id,
        action_type=body.action_type,
        tool_name=body.tool_name,
        agent_id=body.agent_id,
        payload=body.payload,
        content_asset_id=body.content_asset_id,
        idempotency_key=idempotency_key,
        expires_in_hours=body.expires_in_hours,
        correlation_id=get_correlation_id() or "api",
    )
    return _to_approval_response(approval)


@router.get("/approvals", response_model=list[ApprovalResponse])
async def list_approvals(
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ApprovalResponse]:
    approvals = await ApprovalRepository(session, tenant).list_pending(limit=limit)
    return [_to_approval_response(a) for a in approvals]


@router.get("/approvals/{approval_id}", response_model=ApprovalResponse)
async def get_approval(
    approval_id: UUID,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ApprovalResponse:
    approval = await ApprovalRepository(session, tenant).get_by_id(approval_id)
    if approval is None:
        raise NotFoundError("Approval not found in workspace.", code="APPROVAL_NOT_FOUND")
    return _to_approval_response(approval)


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalDecisionResponse)
async def decide_approval_endpoint(
    approval_id: UUID,
    body: ApprovalDecisionRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.APPROVE_ACTIONS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    checkpointer: Annotated[BaseCheckpointSaver[Any], Depends(get_checkpointer)],
    sink: Annotated[SimulatedExecutionSink, Depends(get_simulated_sink)],
) -> ApprovalDecisionResponse:
    approval, flow_result = await decide_approval(
        session,
        tenant=tenant,
        checkpointer=checkpointer,
        sink=sink,
        approval_id=approval_id,
        decision=body.decision,
        expected_payload_sha256=body.expected_payload_sha256,
        notes=body.notes,
        correlation_id=get_correlation_id() or "api",
    )
    return ApprovalDecisionResponse(
        approval=_to_approval_response(approval),
        flow_status=flow_result.status,
        is_simulated=True,
        external_network_called=False,
    )
