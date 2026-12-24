"""Workflow queueing and background execution service using MasterOrchestrator."""

import logging
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.core.config import Settings
from marketpilot.core.errors import KillSwitchActiveError, NotFoundError
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.campaigns import WorkflowRun
from marketpilot.db.repositories import (
    AuditLogRepository,
    BusinessProfileRepository,
    CampaignRepository,
    ContentAssetRepository,
    WorkflowRunRepository,
    WorkspaceRepository,
)
from marketpilot.db.session import session_scope
from marketpilot.llm import LLMProvider
from marketpilot.orchestration import (
    MasterOrchestrator,
    WorkflowInput,
    build_task_plan,
    build_tenant_thread_id,
    classify_intent,
)
from marketpilot.orchestration.guards import check_workspace_mode_allowed

logger = logging.getLogger("marketpilot.services.workflow")


async def queue_workflow_run(
    session: AsyncSession,
    *,
    tenant: TenantContext,
    campaign_id: UUID,
    campaign_goal: str,
    budget_usd: Decimal,
    duration_weeks: int,
    target_channels: tuple[str, ...],
    target_audience_hint: str,
    include_copywriting: bool,
    seed_key: str | None,
    idempotency_key: str | None,
    correlation_id: str,
) -> tuple[WorkflowRun, bool]:
    """Validate and persist a queued WorkflowRun before background execution.

    Returns ``(workflow_run, created_new)`` so duplicate ``Idempotency-Key``
    submissions return the existing run without re-scheduling execution.
    """
    tenant.require_permission(Permission.RUN_CAMPAIGNS)
    check_workspace_mode_allowed(workspace_mode=tenant.workspace_mode)

    campaign = await CampaignRepository(session, tenant).get_by_id(campaign_id)
    if campaign is None:
        raise NotFoundError("Campaign not found in workspace.", code="CAMPAIGN_NOT_FOUND")

    workspace = await WorkspaceRepository(session).get_for_tenant(
        workspace_id=tenant.workspace_id,
        tenant=tenant,
    )
    if workspace is None:
        raise NotFoundError("Workspace not found.", code="WORKSPACE_NOT_FOUND")
    if workspace.kill_switch_active:
        raise KillSwitchActiveError(
            "Workflow halted because the workspace kill switch is active.",
            details={"scope": "workspace"},
        )

    wf_repo = WorkflowRunRepository(session, tenant)
    if idempotency_key:
        existing_runs = await wf_repo.list_runs(campaign_id=campaign_id, limit=200)
        for existing in existing_runs:
            if existing.idempotency_key == idempotency_key:
                return existing, False

    intent = classify_intent(campaign_goal, include_copywriting=include_copywriting)
    plan = build_task_plan(intent, include_copywriting=include_copywriting)
    run_uuid = uuid4()
    thread_id = build_tenant_thread_id(tenant, "workflow", run_uuid)

    run = WorkflowRun(
        id=run_uuid,
        organization_id=tenant.organization_id,
        workspace_id=tenant.workspace_id,
        campaign_id=campaign_id,
        intent_type=intent.value,
        status="queued",
        is_simulated=tenant.is_demo,
        task_plan_json=plan.model_dump(mode="json"),
        llm_provider="mock",
        total_cost_usd=Decimal("0.000000"),
        correlation_id=correlation_id,
        idempotency_key=idempotency_key,
        checkpoint_thread_id=thread_id,
    )
    session.add(run)
    await session.flush()

    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="workflow_queued",
        target_type="workflow_run",
        target_id=run.id,
        correlation_id=correlation_id,
        metadata_json={
            "campaign_id": str(campaign_id),
            "intent_type": intent.value,
            "checkpoint_thread_id": thread_id,
        },
    )
    return run, True


async def _load_business_profile_input(
    session: AsyncSession,
    tenant: TenantContext,
) -> BusinessProfileInput:
    profile = await BusinessProfileRepository(session, tenant).get_for_workspace()
    if profile is None:
        return BusinessProfileInput(
            brand_name="Demo Workspace Brand",
            industry="Marketing (Demo Mode)",
            tagline="Simulated Demo Mode profile",
            products_services=("Campaign Starter Kit",),
            target_markets=("General audience",),
            brand_voice=("clear", "helpful"),
            prohibited_claims=(),
            is_simulated=True,
        )
    return BusinessProfileInput(
        brand_name=profile.brand_name,
        industry=profile.industry,
        tagline=profile.tagline,
        products_services=tuple(profile.products_services or ("Campaign Starter Kit",)),
        target_markets=tuple(profile.target_markets or ("General audience",)),
        brand_voice=tuple(profile.brand_voice or ("clear", "helpful")),
        prohibited_claims=tuple(profile.prohibited_claims or ()),
        is_simulated=True if tenant.is_demo else profile.is_simulated,
    )


async def execute_workflow_background(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    checkpointer: BaseCheckpointSaver[Any] | None,
    llm_provider: LLMProvider,
    settings: Settings,
    tenant: TenantContext,
    workflow_run_id: UUID,
    campaign_id: UUID,
    checkpoint_thread_id: str,
    campaign_request: CampaignRequest,
    include_copywriting: bool,
    correlation_id: str,
) -> None:
    """Execute a queued workflow in an isolated DB session and persist outputs."""
    try:
        async with session_scope(session_factory) as session:
            ws = await WorkspaceRepository(session).get_for_tenant(
                workspace_id=tenant.workspace_id,
                tenant=tenant,
            )
            kill_switch_active = (ws.kill_switch_active if ws else True) or (
                settings.global_kill_switch
            )
            profile_input = await _load_business_profile_input(session, tenant)
            wf_repo = WorkflowRunRepository(session, tenant)
            await wf_repo.update_status(workflow_run_id, "running")

        orchestrator = MasterOrchestrator(
            llm_provider=llm_provider,
            settings=settings,
            checkpointer=checkpointer,
        )
        wf_input = WorkflowInput(
            tenant_context=tenant,
            business_profile=profile_input,
            campaign_request=campaign_request,
            correlation_id=correlation_id,
            include_copywriting=include_copywriting,
            kill_switch_active=kill_switch_active,
            max_retries_per_agent=settings.max_retries_per_agent,
            max_agent_steps=settings.max_agent_steps_per_run,
        )
        result = await orchestrator.run(
            wf_input,
            workflow_run_id=str(workflow_run_id),
            thread_id=checkpoint_thread_id,
        )

        async with session_scope(session_factory) as session:
            wf_repo = WorkflowRunRepository(session, tenant)
            asset_repo = ContentAssetRepository(session, tenant)
            audit_repo = AuditLogRepository(session, tenant)

            last_output_id: UUID | None = None
            for step in result.execution_trace:
                if step.agent_id is None:
                    continue
                agent_run = await wf_repo.record_agent_run(
                    workflow_run_id=workflow_run_id,
                    agent_id=step.agent_id,
                    agent_version="1.0.0",
                    status=step.status,
                    attempt_number=step.attempt_number,
                    input_tokens=step.input_tokens,
                    output_tokens=step.output_tokens,
                    latency_ms=step.latency_ms,
                    error_code=step.error_code,
                    error_message=step.error_message,
                )
                payload_dict: dict[str, Any] | None = None
                schema_ver = f"{step.agent_id}_v1"
                if step.status == "completed":
                    if step.agent_id == "market_research" and result.research_report:
                        payload_dict = result.research_report.model_dump(mode="json")
                    elif step.agent_id == "campaign_strategy" and result.strategy_brief:
                        payload_dict = result.strategy_brief.model_dump(mode="json")
                    elif step.agent_id == "content_copywriting" and result.content_package:
                        payload_dict = result.content_package.model_dump(mode="json")
                if payload_dict is not None:
                    output_row = await wf_repo.record_agent_output(
                        agent_run_id=agent_run.id,
                        schema_version=schema_ver,
                        payload_json=payload_dict,
                        risk_flags=list(result.risk_flags),
                        is_valid=True,
                    )
                    if step.agent_id == "content_copywriting":
                        last_output_id = output_row.id

            if result.content_package is not None:
                for asset in result.content_package.assets:
                    await asset_repo.create_draft(
                        campaign_id=campaign_id,
                        asset_type=asset.asset_type,
                        channel=asset.channel,
                        title=asset.headline[:240],
                        body_json=asset.model_dump(mode="json"),
                        source_output_id=last_output_id,
                    )

            err_code: str | None = None
            err_msg: str | None = None
            if result.error and isinstance(result.error.get("error"), dict):
                err_code = str(result.error["error"].get("code") or "") or None
                err_msg = str(result.error["error"].get("message") or "") or None

            await wf_repo.update_status(
                workflow_run_id,
                result.status.value,
                error_code=err_code,
                error_message=err_msg,
            )
            await audit_repo.append(
                actor_type="system",
                actor_id="master_orchestrator",
                action=f"workflow_{result.status.value}",
                target_type="workflow_run",
                target_id=workflow_run_id,
                correlation_id=correlation_id,
                metadata_json={"step_count": result.step_count},
            )
    except Exception as exc:
        logger.error(
            "Background workflow execution failed",
            extra={"workflow_run_id": str(workflow_run_id), "error_type": type(exc).__name__},
        )
        try:
            async with session_scope(session_factory) as session:
                await WorkflowRunRepository(session, tenant).update_status(
                    workflow_run_id,
                    "failed",
                    error_code="WORKFLOW_EXECUTION_ERROR",
                    error_message="Workflow execution failed unexpectedly.",
                )
        except Exception:
            logger.error("Failed to record workflow failure status")
