"""Workflow launch (202 + BackgroundTasks), polling, agent runs, and output endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.agents.base import CampaignRequest
from marketpilot.api.deps import (
    get_app_settings,
    get_db_session,
    get_llm_provider,
    require_workspace_permission,
)
from marketpilot.api.schemas.workflows import (
    AgentOutputResponse,
    AgentRunResponse,
    WorkflowRunResponse,
    WorkflowStartRequest,
)
from marketpilot.core.config import Settings
from marketpilot.core.errors import NotFoundError
from marketpilot.core.logging import get_correlation_id
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.campaigns import AgentOutput, AgentRun, WorkflowRun
from marketpilot.db.repositories import WorkflowRunRepository
from marketpilot.llm import LLMProvider
from marketpilot.services.workflow_service import execute_workflow_background, queue_workflow_run

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["workflows"])


def _to_run_response(r: WorkflowRun) -> WorkflowRunResponse:
    return WorkflowRunResponse(
        id=str(r.id),
        organization_id=str(r.organization_id),
        workspace_id=str(r.workspace_id),
        campaign_id=str(r.campaign_id),
        intent_type=r.intent_type,
        status=r.status,
        is_simulated=r.is_simulated,
        llm_provider=r.llm_provider,
        total_cost_usd=str(r.total_cost_usd),
        correlation_id=r.correlation_id,
        idempotency_key=r.idempotency_key,
        checkpoint_thread_id=r.checkpoint_thread_id,
        task_plan_json=dict(r.task_plan_json),
        error_code=r.error_code,
        error_message=r.error_message,
        created_at=r.created_at,
    )


def _to_agent_run_response(r: AgentRun) -> AgentRunResponse:
    return AgentRunResponse(
        id=str(r.id),
        workflow_run_id=str(r.workflow_run_id),
        agent_id=r.agent_id,
        agent_version=r.agent_version,
        status=r.status,
        attempt_number=r.attempt_number,
        input_tokens=r.input_tokens,
        output_tokens=r.output_tokens,
        latency_ms=r.latency_ms,
        error_code=r.error_code,
        error_message=r.error_message,
        created_at=r.created_at,
    )


def _to_agent_output_response(o: AgentOutput) -> AgentOutputResponse:
    return AgentOutputResponse(
        id=str(o.id),
        agent_run_id=str(o.agent_run_id),
        schema_version=o.schema_version,
        payload_json=dict(o.payload_json),
        input_artifact_ids=list(o.input_artifact_ids),
        risk_flags=list(o.risk_flags),
        is_simulated=o.is_simulated,
        is_valid=o.is_valid,
        created_at=o.created_at,
    )


@router.post(
    "/campaigns/{campaign_id}/workflows",
    response_model=WorkflowRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_campaign_workflow(
    campaign_id: UUID,
    body: WorkflowStartRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.RUN_CAMPAIGNS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    llm_provider: Annotated[LLMProvider, Depends(get_llm_provider)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> WorkflowRunResponse:
    correlation_id = get_correlation_id() or "api"
    provider_name = str(getattr(llm_provider, "provider_name", settings.llm_provider))
    run, created_new = await queue_workflow_run(
        session,
        tenant=tenant,
        campaign_id=campaign_id,
        campaign_goal=body.campaign_goal,
        budget_usd=body.budget_usd,
        duration_weeks=body.duration_weeks,
        target_channels=body.target_channels,
        target_audience_hint=body.target_audience_hint,
        include_copywriting=body.include_copywriting,
        workflow_intent=body.workflow_intent,
        seed_key=body.seed_key,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        llm_provider_name=provider_name,
    )
    if created_new and run.checkpoint_thread_id is not None:
        # Commit WorkflowRun before scheduling so the background task's isolated DB
        # session is guaranteed to see the persisted row immediately.
        await session.commit()
        campaign_req = CampaignRequest(
            campaign_goal=body.campaign_goal,
            budget_usd=body.budget_usd,
            duration_weeks=body.duration_weeks,
            target_channels=body.target_channels,
            target_audience_hint=body.target_audience_hint,
            seed_key=body.seed_key,
        )
        background_tasks.add_task(
            execute_workflow_background,
            session_factory=request.app.state.session_factory,
            checkpointer=getattr(request.app.state, "checkpointer", None),
            llm_provider=llm_provider,
            settings=settings,
            tenant=tenant,
            workflow_run_id=run.id,
            campaign_id=campaign_id,
            checkpoint_thread_id=run.checkpoint_thread_id,
            campaign_request=campaign_req,
            include_copywriting=body.include_copywriting,
            workflow_intent=body.workflow_intent,
            correlation_id=correlation_id,
        )
    return _to_run_response(run)


@router.get("/workflows", response_model=list[WorkflowRunResponse])
async def list_workflows(
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    campaign_id: Annotated[UUID | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[WorkflowRunResponse]:
    runs = await WorkflowRunRepository(session, tenant).list_runs(
        campaign_id=campaign_id,
        status=status_filter,
        limit=limit,
    )
    return [_to_run_response(r) for r in runs]


@router.get("/workflows/{workflow_run_id}", response_model=WorkflowRunResponse)
async def get_workflow(
    workflow_run_id: UUID,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorkflowRunResponse:
    run = await WorkflowRunRepository(session, tenant).get_run(workflow_run_id)
    if run is None:
        raise NotFoundError("Workflow run not found in workspace.", code="WORKFLOW_RUN_NOT_FOUND")
    return _to_run_response(run)


@router.get("/workflows/{workflow_run_id}/agent-runs", response_model=list[AgentRunResponse])
async def list_workflow_agent_runs(
    workflow_run_id: UUID,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[AgentRunResponse]:
    repo = WorkflowRunRepository(session, tenant)
    if await repo.get_run(workflow_run_id) is None:
        raise NotFoundError("Workflow run not found in workspace.", code="WORKFLOW_RUN_NOT_FOUND")
    runs = await repo.list_agent_runs(workflow_run_id)
    return [_to_agent_run_response(r) for r in runs]


@router.get("/workflows/{workflow_run_id}/outputs", response_model=list[AgentOutputResponse])
async def list_workflow_outputs(
    workflow_run_id: UUID,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[AgentOutputResponse]:
    repo = WorkflowRunRepository(session, tenant)
    if await repo.get_run(workflow_run_id) is None:
        raise NotFoundError("Workflow run not found in workspace.", code="WORKFLOW_RUN_NOT_FOUND")
    outputs = await repo.list_agent_outputs(workflow_run_id)
    return [_to_agent_output_response(o) for o in outputs]
