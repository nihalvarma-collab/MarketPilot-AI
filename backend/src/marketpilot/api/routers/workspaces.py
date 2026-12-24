"""Workspace management, limits, and kill-switch endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import (
    get_db_session,
    get_org_tenant_context,
    get_workspace_tenant_context,
    require_workspace_permission,
)
from marketpilot.api.schemas.identity import (
    KillSwitchRequest,
    WorkspaceCreateRequest,
    WorkspaceLimitsUpdateRequest,
    WorkspaceResponse,
)
from marketpilot.core.errors import NotFoundError
from marketpilot.core.logging import get_correlation_id
from marketpilot.core.tenant import Permission, TenantContext, WorkspaceMode
from marketpilot.db.models.identity import Workspace
from marketpilot.db.repositories import AuditLogRepository, WorkspaceRepository

router = APIRouter(prefix="/api/v1", tags=["workspaces"])


def _to_ws_response(ws: Workspace) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=str(ws.id),
        organization_id=str(ws.organization_id),
        name=ws.name,
        workspace_mode=ws.workspace_mode,
        monthly_budget_cap_usd=str(ws.monthly_budget_cap_usd),
        max_agent_steps_per_run=ws.max_agent_steps_per_run,
        kill_switch_active=ws.kill_switch_active,
        created_at=ws.created_at,
    )


@router.get("/organizations/{org_id}/workspaces", response_model=list[WorkspaceResponse])
async def list_workspaces(
    tenant: Annotated[TenantContext, Depends(get_org_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[WorkspaceResponse]:
    workspaces = await WorkspaceRepository(session).list_for_org(tenant=tenant)
    return [_to_ws_response(ws) for ws in workspaces]


@router.post(
    "/organizations/{org_id}/workspaces",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace(
    body: WorkspaceCreateRequest,
    tenant: Annotated[TenantContext, Depends(get_org_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceResponse:
    # Always creates Demo Mode workspace; Real Business Mode is locked until Phase 11.
    ws = await WorkspaceRepository(session).create(
        tenant=tenant,
        name=body.name,
        workspace_mode=WorkspaceMode.DEMO,
        monthly_budget_cap_usd=body.monthly_budget_cap_usd,
        max_agent_steps_per_run=body.max_agent_steps_per_run,
    )
    return _to_ws_response(ws)


@router.get("/workspaces/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: UUID,
    tenant: Annotated[TenantContext, Depends(get_workspace_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceResponse:
    ws = await WorkspaceRepository(session).get_for_tenant(
        workspace_id=workspace_id,
        tenant=tenant,
    )
    if ws is None:
        raise NotFoundError("Workspace not found.", code="WORKSPACE_NOT_FOUND")
    return _to_ws_response(ws)


@router.patch("/workspaces/{workspace_id}/limits", response_model=WorkspaceResponse)
async def update_workspace_limits(
    workspace_id: UUID,
    body: WorkspaceLimitsUpdateRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.MANAGE_LIMITS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceResponse:
    ws = await WorkspaceRepository(session).update_limits(
        tenant=tenant,
        workspace_id=workspace_id,
        monthly_budget_cap_usd=body.monthly_budget_cap_usd,
        max_agent_steps_per_run=body.max_agent_steps_per_run,
    )
    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="workspace_limits_updated",
        target_type="workspace",
        target_id=ws.id,
        correlation_id=get_correlation_id() or "api",
        metadata_json={
            "monthly_budget_cap_usd": str(ws.monthly_budget_cap_usd),
            "max_agent_steps_per_run": ws.max_agent_steps_per_run,
        },
    )
    return _to_ws_response(ws)


@router.post("/workspaces/{workspace_id}/kill-switch", response_model=WorkspaceResponse)
async def toggle_kill_switch(
    workspace_id: UUID,
    body: KillSwitchRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.TOGGLE_KILL_SWITCH)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkspaceResponse:
    ws = await WorkspaceRepository(session).set_kill_switch(
        tenant=tenant,
        workspace_id=workspace_id,
        active=body.active,
    )
    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="kill_switch_enabled" if body.active else "kill_switch_disabled",
        target_type="workspace",
        target_id=ws.id,
        correlation_id=get_correlation_id() or "api",
        metadata_json={"kill_switch_active": body.active},
    )
    return _to_ws_response(ws)
