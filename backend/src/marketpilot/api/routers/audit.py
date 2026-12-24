"""Strictly read-only append-only audit log retrieval endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import get_db_session, require_workspace_permission
from marketpilot.api.schemas.campaigns import AuditLogResponse
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.assets_governance import AuditLog
from marketpilot.db.repositories import AuditLogRepository

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/audit-logs", tags=["audit"])


def _to_audit_response(entry: AuditLog) -> AuditLogResponse:
    return AuditLogResponse(
        id=str(entry.id),
        organization_id=str(entry.organization_id),
        workspace_id=str(entry.workspace_id),
        actor_type=entry.actor_type,
        actor_id=entry.actor_id,
        action=entry.action,
        target_type=entry.target_type,
        target_id=str(entry.target_id) if entry.target_id else None,
        correlation_id=entry.correlation_id,
        is_simulated=entry.is_simulated,
        metadata_json=dict(entry.metadata_json),
        created_at=entry.created_at,
    )


@router.get("", response_model=list[AuditLogResponse])
async def list_audit_logs(
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.VIEW_AUDIT_LOGS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    action: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditLogResponse]:
    entries = await AuditLogRepository(session, tenant).list_logs(action=action, limit=limit)
    return [_to_audit_response(e) for e in entries]
