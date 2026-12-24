"""Tenant-scoped repository for workflow runs, agent runs, and agent outputs."""

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select

from marketpilot.core.errors import NotFoundError
from marketpilot.core.tenant import Permission
from marketpilot.db.models.campaigns import AgentOutput, AgentRun, WorkflowRun
from marketpilot.db.repositories.base import TenantScopedRepository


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
    ) -> WorkflowRun:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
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
        )
        self._session.add(run)
        await self._session.flush()
        return run

    async def get_run(self, workflow_run_id: UUID) -> WorkflowRun | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(WorkflowRun).where(
            WorkflowRun.id == workflow_run_id,
            *self._scope_filters(WorkflowRun),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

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

    async def update_status(self, workflow_run_id: UUID, status: str) -> WorkflowRun:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        run = await self.get_run(workflow_run_id)
        if run is None:
            raise NotFoundError(
                f"WorkflowRun '{workflow_run_id}' not found in workspace.",
                code="WORKFLOW_RUN_NOT_FOUND",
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
