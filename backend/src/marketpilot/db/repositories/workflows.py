"""Tenant-scoped repository for workflow runs, agent runs, and agent outputs."""

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from marketpilot.core.errors import ConflictError, NotFoundError, ValidationFailureError
from marketpilot.core.tenant import Permission
from marketpilot.db.models.campaigns import AgentOutput, AgentRun, WorkflowRun
from marketpilot.db.repositories.base import TenantScopedRepository
from marketpilot.orchestration.checkpointer import validate_tenant_thread_id

_VALID_WORKFLOW_STATUSES: frozenset[str] = frozenset(
    {
        "queued",
        "running",
        "awaiting_approval",
        "completed",
        "failed",
        "cancelled",
    }
)


class WorkflowRunRepository(TenantScopedRepository):
    """Persists orchestrator run state without coupling ORM logic into agents."""

    async def create_run(
        self,
        *,
        campaign_id: UUID,
        intent_type: str,
        correlation_id: str,
        task_plan_json: dict[str, Any],
        llm_provider: str = "mock",
        idempotency_key: str | None = None,
        checkpoint_thread_id: str | None = None,
    ) -> WorkflowRun:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        if checkpoint_thread_id is not None:
            validate_tenant_thread_id(
                checkpoint_thread_id,
                self.tenant,
                expected_kind="workflow",
            )
        run = WorkflowRun(
            **self._tenant_kwargs(),
            campaign_id=campaign_id,
            intent_type=intent_type,
            status="queued",
            is_simulated=self.tenant.is_demo,
            task_plan_json=task_plan_json,
            llm_provider=llm_provider,
            total_cost_usd=Decimal("0.000000"),
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
            checkpoint_thread_id=checkpoint_thread_id,
        )
        self._session.add(run)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Workflow run conflicts with an existing idempotency key or checkpoint thread.",
                code="WORKFLOW_RUN_CONFLICT",
            ) from exc
        return run

    async def get_run(self, workflow_run_id: UUID) -> WorkflowRun | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(WorkflowRun).where(
            WorkflowRun.id == workflow_run_id,
            *self._scope_filters(WorkflowRun),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_thread_id(self, checkpoint_thread_id: str) -> WorkflowRun | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        validate_tenant_thread_id(
            checkpoint_thread_id,
            self.tenant,
            expected_kind="workflow",
        )
        stmt = select(WorkflowRun).where(
            WorkflowRun.checkpoint_thread_id == checkpoint_thread_id,
            *self._scope_filters(WorkflowRun),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(self, idempotency_key: str) -> WorkflowRun | None:
        """Lookup a workflow run by workspace-unique idempotency_key in O(1)."""
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(WorkflowRun).where(
            WorkflowRun.idempotency_key == idempotency_key,
            *self._scope_filters(WorkflowRun),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_runs(
        self,
        *,
        campaign_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[WorkflowRun]:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(WorkflowRun).where(*self._scope_filters(WorkflowRun))
        if campaign_id is not None:
            stmt = stmt.where(WorkflowRun.campaign_id == campaign_id)
        if status is not None:
            stmt = stmt.where(WorkflowRun.status == status)
        stmt = stmt.order_by(WorkflowRun.created_at.desc()).limit(max(1, min(limit, 200)))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def record_agent_run(
        self,
        *,
        workflow_run_id: UUID,
        agent_id: str,
        agent_version: str,
        status: str,
        attempt_number: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
        latency_ms: int = 0,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> AgentRun:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        agent_run = AgentRun(
            **self._tenant_kwargs(),
            workflow_run_id=workflow_run_id,
            agent_id=agent_id,
            agent_version=agent_version,
            status=status,
            attempt_number=attempt_number,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            error_code=error_code,
            error_message=error_message,
        )
        self._session.add(agent_run)
        await self._session.flush()
        return agent_run

    async def record_agent_output(
        self,
        *,
        agent_run_id: UUID,
        schema_version: str,
        payload_json: dict[str, Any],
        input_artifact_ids: list[str] | None = None,
        risk_flags: list[str] | None = None,
        is_valid: bool = True,
    ) -> AgentOutput:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        output = AgentOutput(
            **self._tenant_kwargs(),
            agent_run_id=agent_run_id,
            schema_version=schema_version,
            payload_json=payload_json,
            input_artifact_ids=list(input_artifact_ids or ()),
            risk_flags=list(risk_flags or ()),
            is_simulated=self.tenant.is_demo,
            is_valid=is_valid,
        )
        self._session.add(output)
        await self._session.flush()
        return output

    async def set_checkpoint_thread_id(
        self,
        workflow_run_id: UUID,
        checkpoint_thread_id: str,
    ) -> WorkflowRun:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        validate_tenant_thread_id(
            checkpoint_thread_id,
            self.tenant,
            expected_kind="workflow",
        )
        run = await self.get_run(workflow_run_id)
        if run is None:
            raise NotFoundError(
                f"WorkflowRun '{workflow_run_id}' not found in workspace.",
                code="WORKFLOW_RUN_NOT_FOUND",
            )
        if (
            run.checkpoint_thread_id is not None
            and run.checkpoint_thread_id != checkpoint_thread_id
        ):
            raise ConflictError(
                "WorkflowRun is already bound to a different checkpoint thread.",
                code="CHECKPOINT_THREAD_CONFLICT",
            )
        run.checkpoint_thread_id = checkpoint_thread_id
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Checkpoint thread ID is already assigned in this workspace.",
                code="WORKFLOW_RUN_CONFLICT",
            ) from exc
        return run

    async def update_status(
        self,
        workflow_run_id: UUID,
        status: str,
        *,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> WorkflowRun:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        if status not in _VALID_WORKFLOW_STATUSES:
            raise ValidationFailureError(
                f"Invalid workflow status '{status}'.",
                code="INVALID_WORKFLOW_STATUS",
                retryable=False,
            )
        run = await self.get_run(workflow_run_id)
        if run is None:
            raise NotFoundError(
                f"WorkflowRun '{workflow_run_id}' not found in workspace.",
                code="WORKFLOW_RUN_NOT_FOUND",
            )
        run.status = status
        if error_code is not None:
            run.error_code = error_code
        if error_message is not None:
            run.error_message = error_message
        await self._session.flush()
        return run

    async def record_approval_outcome(
        self,
        workflow_run_id: UUID,
        *,
        status: str,
    ) -> WorkflowRun:
        """Complete or cancel an awaiting_approval run using APPROVE_ACTIONS permission."""
        self.tenant.require_permission(Permission.APPROVE_ACTIONS)
        if status not in ("completed", "cancelled"):
            raise ValidationFailureError(
                "Approval outcome status must be 'completed' or 'cancelled'.",
                code="INVALID_WORKFLOW_STATUS",
                retryable=False,
            )
        run = await self.get_run(workflow_run_id)
        if run is None:
            raise NotFoundError(
                f"WorkflowRun '{workflow_run_id}' not found in workspace.",
                code="WORKFLOW_RUN_NOT_FOUND",
            )
        if run.status != "awaiting_approval":
            raise ConflictError(
                f"WorkflowRun '{workflow_run_id}' is in status '{run.status}', "
                "expected 'awaiting_approval'.",
                code="WORKFLOW_NOT_AWAITING_APPROVAL",
            )
        run.status = status
        await self._session.flush()
        return run

    async def list_agent_runs(self, workflow_run_id: UUID) -> list[AgentRun]:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = (
            select(AgentRun)
            .where(
                AgentRun.workflow_run_id == workflow_run_id,
                *self._scope_filters(AgentRun),
            )
            .order_by(AgentRun.created_at.asc(), AgentRun.attempt_number.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_agent_outputs(
        self,
        workflow_run_id: UUID,
        *,
        limit: int = 100,
    ) -> list[AgentOutput]:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = (
            select(AgentOutput)
            .join(AgentRun, AgentOutput.agent_run_id == AgentRun.id)
            .where(
                AgentRun.workflow_run_id == workflow_run_id,
                *self._scope_filters(AgentOutput),
                *self._scope_filters(AgentRun),
            )
            .order_by(AgentOutput.created_at.asc())
            .limit(max(1, min(limit, 200)))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
