"""Append-only tenant-scoped repository for immutable audit logs.

By design, this repository exposes ONLY ``append`` and ``list_logs``.
No update or delete operations exist at the repository API level.
"""

from typing import Any, Literal
from uuid import UUID

from sqlalchemy import select

from marketpilot.core.tenant import Permission
from marketpilot.db.models.assets_governance import AuditLog
from marketpilot.db.repositories.base import TenantScopedRepository

ActorType = Literal["user", "agent", "system"]


class AuditLogRepository(TenantScopedRepository):
    """Immutable audit trail writer and reader strictly scoped to one workspace."""

    async def append(
        self,
        *,
        actor_type: ActorType,
        actor_id: str,
        action: str,
        target_type: str,
        correlation_id: str,
        target_id: UUID | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Append one immutable audit event."""
        entry = AuditLog(
            **self._tenant_kwargs(),
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            correlation_id=correlation_id,
            is_simulated=self.tenant.is_demo,
            metadata_json=dict(metadata_json) if metadata_json else {},
        )
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def list_logs(
        self,
        *,
        action: str | None = None,
        limit: int = 100,
    ) -> list[AuditLog]:
        """List audit events for the caller's workspace (requires VIEW_AUDIT_LOGS)."""
        self.tenant.require_permission(Permission.VIEW_AUDIT_LOGS)
        stmt = select(AuditLog).where(*self._scope_filters(AuditLog))
        if action is not None:
            stmt = stmt.where(AuditLog.action == action)
        stmt = stmt.order_by(AuditLog.created_at.desc()).limit(max(1, min(limit, 500)))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
