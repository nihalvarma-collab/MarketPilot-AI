"""Tenant-scoped repository for payload-hash-bound human approvals."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from marketpilot.core.errors import (
    ApprovalPayloadMismatchError,
    ApprovalRequiredError,
    ConflictError,
    NotFoundError,
    ValidationFailureError,
)
from marketpilot.core.tenant import Permission
from marketpilot.db.models.assets_governance import Approval
from marketpilot.db.repositories.base import TenantScopedRepository
from marketpilot.orchestration.checkpointer import validate_tenant_thread_id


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
        checkpoint_thread_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> Approval:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        if checkpoint_thread_id is not None:
            validate_tenant_thread_id(
                checkpoint_thread_id,
                self.tenant,
                expected_kind="approval",
            )
        if idempotency_key is not None:
            existing = await self.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                raise ConflictError(
                    "An approval request with this idempotency key already exists.",
                    code="APPROVAL_IDEMPOTENCY_CONFLICT",
                )
        approval = Approval(
            **self._tenant_kwargs(),
            workflow_run_id=workflow_run_id,
            content_asset_id=content_asset_id,
            checkpoint_thread_id=checkpoint_thread_id,
            idempotency_key=idempotency_key,
            action_type=action_type,
            status="pending",
            payload_sha256=payload_sha256,
            requested_by_user_id=self.tenant.user_id,
            is_simulated=self.tenant.is_demo,
            expires_at=expires_at,
        )
        self._session.add(approval)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Approval request conflicts with an existing record.",
                code="APPROVAL_CONFLICT",
            ) from exc
        return approval

    async def get_by_id(
        self,
        approval_id: UUID,
        *,
        for_update: bool = False,
    ) -> Approval | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(Approval).where(
            Approval.id == approval_id,
            *self._scope_filters(Approval),
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(self, idempotency_key: str) -> Approval | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(Approval).where(
            Approval.idempotency_key == idempotency_key,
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

    async def list_for_workflow(
        self,
        workflow_run_id: UUID,
        *,
        status: str | None = None,
    ) -> list[Approval]:
        """List tenant-scoped approvals belonging to a single workflow run."""
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(Approval).where(
            Approval.workflow_run_id == workflow_run_id,
            *self._scope_filters(Approval),
        )
        if status is not None:
            stmt = stmt.where(Approval.status == status)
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
        for_update: bool = True,
    ) -> Approval:
        """Resolve a pending approval using authenticated TenantContext only.

        Uses ``SELECT ... FOR UPDATE`` by default to prevent concurrent double
        decisions. Never accepts a client-supplied ``decider_role``.
        """
        self.tenant.require_permission(Permission.APPROVE_ACTIONS)
        if decision not in ("approved", "rejected"):
            raise ValidationFailureError(
                "Approval decision must be 'approved' or 'rejected'.",
                code="INVALID_APPROVAL_DECISION",
                retryable=False,
            )
        approval = await self.get_by_id(approval_id, for_update=for_update)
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
