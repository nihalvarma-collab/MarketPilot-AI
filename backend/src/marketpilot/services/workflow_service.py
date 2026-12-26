"""Workflow queueing and background execution service using MasterOrchestrator."""

import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from marketpilot.agents import build_default_registry
from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.core.config import Settings
from marketpilot.core.errors import (
    BudgetLimitExceededError,
    ConflictError,
    KillSwitchActiveError,
    NotFoundError,
)
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.campaigns import WorkflowRun
from marketpilot.db.repositories import (
    AnalyticsSnapshotRepository,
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
    WorkflowIntent,
    build_task_plan,
    build_tenant_thread_id,
    classify_intent,
)
from marketpilot.orchestration.guards import check_workspace_mode_allowed

logger = logging.getLogger("marketpilot.services.workflow")

# Registry-aligned map: agent_id -> (FinalWorkflowOutput attribute, schema_version).
_AGENT_OUTPUT_SPECS: dict[str, tuple[str, str]] = {
    "market_research": ("research_report", "market_research_v1"),
    "audience_persona": ("audience_report", "audience_persona_v1"),
    "seo_keyword": ("seo_plan", "seo_keyword_v1"),
    "campaign_strategy": ("strategy_brief", "campaign_strategy_v1"),
    "content_copywriting": ("content_package", "content_copywriting_v1"),
    "creative_direction": ("creative_brief", "creative_direction_v1"),
    "social_media": ("social_plan", "social_media_v1"),
    "email_marketing": ("email_plan", "email_marketing_v1"),
    "brand_safety": ("brand_safety_report", "brand_safety_v1"),
    "analytics_optimization": ("analytics_report", "analytics_optimization_v1"),
}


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
    workflow_intent: WorkflowIntent | None = None,
    seed_key: str | None,
    idempotency_key: str | None,
    correlation_id: str,
    llm_provider_name: str = "mock",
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
        existing = await wf_repo.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            return existing, False

    if budget_usd > campaign.budget_cap_usd:
        raise BudgetLimitExceededError(
            f"Requested workflow budget (${budget_usd}) exceeds campaign budget cap "
            f"(${campaign.budget_cap_usd}).",
            details={
                "scope": "campaign",
                "requested_budget_usd": str(budget_usd),
                "budget_cap_usd": str(campaign.budget_cap_usd),
            },
        )

    registry = build_default_registry()
    intent = classify_intent(
        campaign_goal,
        include_copywriting=include_copywriting,
        explicit_intent=workflow_intent,
    )
    plan = build_task_plan(
        intent,
        include_copywriting=include_copywriting,
        registry=registry,
    )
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
        llm_provider=llm_provider_name,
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
            "llm_provider": llm_provider_name,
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


async def _persist_draft_assets(
    asset_repo: ContentAssetRepository,
    *,
    campaign_id: UUID,
    output_ids_by_agent: dict[str, UUID],
    result: Any,
) -> None:
    """Persist draft content assets for copy, social, email, creative, and SEO outputs."""
    if result.content_package is not None:
        src_id = output_ids_by_agent.get("content_copywriting")
        for asset in result.content_package.assets:
            await asset_repo.create_draft(
                campaign_id=campaign_id,
                asset_type=asset.asset_type,
                channel=asset.channel,
                title=asset.headline[:240],
                body_json=asset.model_dump(mode="json"),
                source_output_id=src_id,
            )

    if result.creative_brief is not None:
        src_id = output_ids_by_agent.get("creative_direction")
        for concept in result.creative_brief.concepts:
            await asset_repo.create_draft(
                campaign_id=campaign_id,
                asset_type="creative_brief",
                channel=concept.channel,
                title=concept.title[:240],
                body_json=concept.model_dump(mode="json"),
                source_output_id=src_id,
            )

    if result.social_plan is not None:
        src_id = output_ids_by_agent.get("social_media")
        for post in result.social_plan.posts:
            await asset_repo.create_draft(
                campaign_id=campaign_id,
                asset_type="social_post_draft",
                channel=post.platform,
                title=f"{post.platform.title()} Draft: {post.post_id}"[:240],
                body_json=post.model_dump(mode="json"),
                source_output_id=src_id,
            )

    if result.email_plan is not None:
        src_id = output_ids_by_agent.get("email_marketing")
        for email_step in result.email_plan.email_sequences:
            await asset_repo.create_draft(
                campaign_id=campaign_id,
                asset_type="email_sequence_draft",
                channel="email",
                title=email_step.subject_line[:240],
                body_json=email_step.model_dump(mode="json"),
                source_output_id=src_id,
            )

    if result.seo_plan is not None:
        src_id = output_ids_by_agent.get("seo_keyword")
        for cluster in result.seo_plan.keyword_clusters:
            await asset_repo.create_draft(
                campaign_id=campaign_id,
                asset_type="seo_cluster_brief",
                channel="blog_seo",
                title=cluster.target_page_title[:240],
                body_json=cluster.model_dump(mode="json"),
                source_output_id=src_id,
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
    workflow_intent: WorkflowIntent | None = None,
    correlation_id: str,
) -> None:
    """Execute a queued workflow in an isolated DB session and persist all agent outputs."""
    registry = build_default_registry()
    try:
        async with session_scope(session_factory) as session:
            ws = await WorkspaceRepository(session).get_for_tenant(
                workspace_id=tenant.workspace_id,
                tenant=tenant,
            )
            kill_switch_active = (ws.kill_switch_active if ws else True) or (
                settings.global_kill_switch
            )
            ws_max_steps = (
                ws.max_agent_steps_per_run if ws else settings.max_agent_steps_per_run
            )
            effective_max_steps = min(settings.max_agent_steps_per_run, ws_max_steps)
            profile_input = await _load_business_profile_input(session, tenant)
            wf_repo = WorkflowRunRepository(session, tenant)
            await wf_repo.update_status(workflow_run_id, "running")

        resolved_intent = classify_intent(
            campaign_request.campaign_goal,
            include_copywriting=include_copywriting,
            explicit_intent=workflow_intent,
        )
        orchestrator = MasterOrchestrator(
            llm_provider=llm_provider,
            settings=settings,
            registry=registry,
            checkpointer=checkpointer,
        )
        provider_name = str(getattr(llm_provider, "provider_name", settings.llm_provider))
        # GeminiLLMProvider already performs bounded transient retries internally;
        # avoid multiplying retries across orchestrator + provider on free-tier quotas.
        effective_max_retries = 0 if provider_name == "gemini" else settings.max_retries_per_agent
        wf_input = WorkflowInput(
            tenant_context=tenant,
            business_profile=profile_input,
            campaign_request=campaign_request,
            correlation_id=correlation_id,
            workflow_intent=resolved_intent,
            include_copywriting=include_copywriting,
            kill_switch_active=kill_switch_active,
            max_retries_per_agent=effective_max_retries,
            max_agent_steps=effective_max_steps,
        )
        result = await orchestrator.run(
            wf_input,
            workflow_run_id=str(workflow_run_id),
            thread_id=checkpoint_thread_id,
        )

        async with session_scope(session_factory) as session:
            wf_repo = WorkflowRunRepository(session, tenant)
            asset_repo = ContentAssetRepository(session, tenant)
            analytics_repo = AnalyticsSnapshotRepository(session, tenant)
            audit_repo = AuditLogRepository(session, tenant)

            output_ids_by_agent: dict[str, UUID] = {}
            for step in result.execution_trace:
                if step.agent_id is None:
                    continue
                agent_version = (
                    registry.get_metadata(step.agent_id).version
                    if registry.has_agent(step.agent_id)
                    else "1.0.0"
                )
                agent_run = await wf_repo.record_agent_run(
                    workflow_run_id=workflow_run_id,
                    agent_id=step.agent_id,
                    agent_version=agent_version,
                    status=step.status,
                    attempt_number=step.attempt_number,
                    input_tokens=step.input_tokens,
                    output_tokens=step.output_tokens,
                    latency_ms=step.latency_ms,
                    error_code=step.error_code,
                    error_message=step.error_message,
                )
                spec = _AGENT_OUTPUT_SPECS.get(step.agent_id)
                if step.status == "completed" and spec is not None:
                    attr_name, schema_ver = spec
                    payload_model = getattr(result, attr_name, None)
                    if payload_model is not None:
                        step_flags = list(result.risk_flags_by_agent.get(step.agent_id, ()))
                        output_row = await wf_repo.record_agent_output(
                            agent_run_id=agent_run.id,
                            schema_version=schema_ver,
                            payload_json=payload_model.model_dump(mode="json"),
                            risk_flags=step_flags,
                            is_valid=True,
                        )
                        output_ids_by_agent[step.agent_id] = output_row.id

            await _persist_draft_assets(
                asset_repo,
                campaign_id=campaign_id,
                output_ids_by_agent=output_ids_by_agent,
                result=result,
            )

            if result.analytics_report is not None:
                today = datetime.now(tz=UTC).date()
                for ch_perf in result.analytics_report.channel_performance:
                    try:
                        await analytics_repo.record_snapshot(
                            campaign_id=campaign_id,
                            channel=ch_perf.channel,
                            metric_date=today,
                            metrics_json=ch_perf.model_dump(mode="json"),
                            source="simulated_demo" if result.is_simulated else "workflow",
                        )
                    except ConflictError:
                        # Idempotent daily snapshot: keep existing row for same date/channel.
                        continue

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
                metadata_json={
                    "step_count": result.step_count,
                    "intent_type": resolved_intent.value,
                    "risk_flag_count": len(result.risk_flags),
                },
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
