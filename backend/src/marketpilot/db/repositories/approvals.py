"""Tenant-scoped repository for payload-hash-bound human approvals."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from marketpilot.core.errors import (
    ApprovalPayloadMismatchError,
    ApprovalRequiredError,
    NotFoundError,
)
from marketpilot.core.tenant import Permission
from marketpilot.db.models.assets_governance import Approval
from marketpilot.db.repositories.base import TenantScopedRepository


class ApprovalRepository(TenantScopedRepository):
    """Persists and resolves human approval records within one workspace."""

    async def create_request(
        self,
        *,
        workflow_run_id: UUID,
        action_type: str,
        payload_sha256: str,
        expires_at: datetime,
        content_asset_id: UUID | None = None,
    ) -> Approval:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        approval = Approval(
            **self._tenant_kwargs(),
            workflow_run_id=workflow_run_id,
            content_asset_id=content_asset_id,
            action_type=action_type,
            status="pending",
            payload_sha256=payload_sha256,
            requested_by_user_id=self.tenant.user_id,
            is_simulated=self.tenant.is_demo,
            expires_at=expires_at,
        )
        self._session.add(approval)
        await self._session.flush()
        return approval

    async def get_by_id(self, approval_id: UUID) -> Approval | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(Approval).where(
            Approval.id == approval_id,
            *self._scope_filters(Approval),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_pending(self, *, limit: int = 50) -> list[Approval]:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = (
            select(Approval)
            .where(
                Approval.status == "pending",
                *self._scope_filters(Approval),
            )
            .order_by(Approval.expires_at.asc())
            .limit(max(1, min(limit, 200)))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def decide(
        self,
        *,
        approval_id: UUID,
        decision: Literal["approved", "rejected"],
        expected_payload_sha256: str,
        notes: str = "",
        now: datetime | None = None,
    ) -> Approval:
        self.tenant.require_permission(Permission.APPROVE_ACTIONS)
        approval = await self.get_by_id(approval_id)
        if approval is None:
            raise NotFoundError(
                f"Approval '{approval_id}' not found in workspace.",
                code="APPROVAL_NOT_FOUND",
            )
        if approval.status != "pending":
            raise ApprovalRequiredError(
                f"Approval '{approval_id}' is already in status '{approval.status}'.",
                code="APPROVAL_NOT_PENDING",
            )
        current_time = now if now is not None else datetime.now(tz=UTC)
        if approval.expires_at <= current_time:
            approval.status = "expired"
            await self._session.flush()
            raise ApprovalRequiredError(
                f"Approval '{approval_id}' has expired.",
                code="APPROVAL_EXPIRED",
            )
        if approval.payload_sha256 != expected_payload_sha256:
            raise ApprovalPayloadMismatchError(
                "Payload hash does not match the approval request.",
                details={"approval_id": str(approval_id)},
            )

        approval.status = decision
        approval.decided_by_user_id = self.tenant.user_id
        approval.decision_notes = notes
        approval.decided_at = current_time
        await self._session.flush()
        return approval
