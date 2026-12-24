"""Integration tests for MasterOrchestrator and async approval checkpoint integration."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from marketpilot.core.config import Settings
from marketpilot.core.errors import (
    AuthorizationError,
    ConfigurationError,
    ValidationFailureError,
)
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.demo import (
    create_brewnest_mock_fixtures,
    create_demo_tenant_context,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)
from marketpilot.llm import MockLLMProvider
from marketpilot.orchestration import (
    CHECKPOINT_ALLOWED_MSGPACK_MODULES,
    ApprovalDecisionInput,
    ApprovalWorkflowStub,
    CampaignStrategyOutput,
    ContentCopywritingOutput,
    FinalWorkflowOutput,
    MarketResearchOutput,
    MasterOrchestrator,
    WorkflowInput,
    WorkflowStatus,
    build_tenant_thread_id,
    create_in_memory_checkpointer,
)
from marketpilot.tools import SimulatedExecutionSink

BASE_NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
SECRET_CAPTION = "PRIVATE_TENANT_A_ASYNC_PAYLOAD_4419"


def _wf_input(
    *,
    tenant: TenantContext | None = None,
    correlation_id: str = "corr_cp_int",
) -> WorkflowInput:
    return WorkflowInput(
        tenant_context=tenant or create_demo_tenant_context(role=Role.MARKETER),
        business_profile=get_brewnest_profile(),
        campaign_request=get_default_brewnest_campaign_request(),
        correlation_id=correlation_id,
    )


def _decision(payload_hash: str, role: Role = Role.APPROVER) -> ApprovalDecisionInput:
    return ApprovalDecisionInput(
        decision="approved",
        decider_role=role,
        expected_payload_sha256=payload_hash,
        approval_id="appr_async_01",
        notes="Approved asynchronously.",
        decided_at=BASE_NOW + timedelta(minutes=5),
    )


def _assert_strict_serde(serde: Any) -> None:
    assert isinstance(serde, JsonPlusSerializer)
    assert serde.pickle_fallback is False
    assert serde._allowed_json_modules is None
    assert serde._allowed_msgpack_modules == set(CHECKPOINT_ALLOWED_MSGPACK_MODULES)


async def test_orchestrator_without_checkpointer_remains_stateless() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
    )
    assert orch.get_graph().checkpointer is None
    result = await orch.run(_wf_input())
    assert result.status == WorkflowStatus.COMPLETED


async def test_orchestrator_injects_checkpointer_and_persists_tenant_thread() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    saver = create_in_memory_checkpointer()
    _assert_strict_serde(saver.serde)

    orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
        checkpointer=saver,
    )
    assert orch.get_graph().checkpointer is saver

    wf_input = _wf_input(correlation_id="corr_cp_persist")
    result = await orch.run(wf_input, workflow_run_id="run_cp_01")
    assert result.status == WorkflowStatus.COMPLETED

    expected_thread_id = build_tenant_thread_id(
        wf_input.tenant_context,
        "workflow",
        "run_cp_01",
    )
    snapshot = await orch.get_graph().aget_state(
        {"configurable": {"thread_id": expected_thread_id}}
    )
    assert snapshot is not None
    assert snapshot.values["workflow_run_id"] == "run_cp_01"
    assert isinstance(snapshot.values["research_output"], MarketResearchOutput)
    assert isinstance(snapshot.values["strategy_output"], CampaignStrategyOutput)
    assert isinstance(snapshot.values["copywriting_output"], ContentCopywritingOutput)
    assert isinstance(snapshot.values["final_output"], FinalWorkflowOutput)
    assert snapshot.metadata["organization_id"] == str(wf_input.tenant_context.organization_id)
    assert snapshot.metadata["workspace_id"] == str(wf_input.tenant_context.workspace_id)
    assert snapshot.metadata["workspace_mode"] == wf_input.tenant_context.workspace_mode.value
    assert snapshot.metadata["workflow_kind"] == "workflow"


async def test_orchestrator_passes_explicit_thread_id_and_rejects_bad_threads() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    saver = create_in_memory_checkpointer()
    orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
        checkpointer=saver,
    )

    wf_input = _wf_input()
    explicit_thread = build_tenant_thread_id(
        wf_input.tenant_context,
        "workflow",
        "custom_wf_01",
    )
    captured_configs: list[dict[str, Any]] = []
    original_ainvoke = orch._graph.ainvoke

    async def spy_ainvoke(state: Any, config: dict[str, Any]) -> Any:
        captured_configs.append(config)
        return await original_ainvoke(state, config=config)

    orch._graph.ainvoke = spy_ainvoke
    result = await orch.run(wf_input, thread_id=explicit_thread)
    assert result.status == WorkflowStatus.COMPLETED
    assert len(captured_configs) == 1
    assert captured_configs[0]["configurable"]["thread_id"] == explicit_thread
    assert captured_configs[0]["metadata"]["workflow_kind"] == "workflow"

    foreign_tenant = TenantContext(
        user_id=uuid4(),
        organization_id=uuid4(),
        workspace_id=wf_input.tenant_context.workspace_id,
        role=Role.MARKETER,
        workspace_mode=WorkspaceMode.DEMO,
    )
    foreign_thread = build_tenant_thread_id(foreign_tenant, "workflow", "custom_wf_02")
    with pytest.raises(AuthorizationError) as exc_cross:
        await orch.run(wf_input, thread_id=foreign_thread)
    assert exc_cross.value.code == "TENANT_ACCESS_DENIED"

    with pytest.raises(ValidationFailureError):
        await orch.run(wf_input, thread_id="plain_unscoped_thread")


async def test_approval_stub_default_checkpointer_uses_strict_serde() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)
    _assert_strict_serde(stub._checkpointer.serde)


async def test_async_approval_pause_resume_security_and_no_duplicate_execution() -> None:
    sink = SimulatedExecutionSink()
    saver = create_in_memory_checkpointer()
    _assert_strict_serde(saver.serde)
    stub = ApprovalWorkflowStub(sink=sink, checkpointer=saver)

    marketer = create_demo_tenant_context(role=Role.MARKETER)
    approver = create_demo_tenant_context(role=Role.APPROVER)
    wrong_org = TenantContext(
        user_id=uuid4(),
        organization_id=uuid4(),
        workspace_id=marketer.workspace_id,
        role=Role.APPROVER,
        workspace_mode=WorkspaceMode.DEMO,
    )
    wrong_mode = approver.model_copy(update={"workspace_mode": WorkspaceMode.REAL})
    thread_id = build_tenant_thread_id(marketer, "approval", "async_appr_01")

    paused = await stub.astart(
        thread_id=thread_id,
        tenant_context=marketer,
        action_type="social_post",
        tool_name="sim_publish_social",
        agent_id="social_media",
        payload={"caption": SECRET_CAPTION},
        expires_at=BASE_NOW + timedelta(hours=24),
        idempotency_key=None,
    )
    assert paused.paused is True
    assert paused.status == "awaiting_approval"
    assert paused.approval_request is not None
    assert sink.list_records() == ()

    # Missing TenantContext rejected
    with pytest.raises(ConfigurationError) as exc_missing:
        await stub.aresume(
            thread_id=thread_id,
            tenant_context=None,  # type: ignore[arg-type]
            decision=_decision(paused.approval_request["payload_sha256"]),
        )
    assert exc_missing.value.code == "TENANT_CONTEXT_REQUIRED"

    # Cross-tenant and wrong workspace_mode rejected without leaking payload
    for attacker in (wrong_org, wrong_mode):
        with pytest.raises(AuthorizationError) as exc_tenant:
            await stub.aresume(
                thread_id=thread_id,
                tenant_context=attacker,
                decision=_decision(paused.approval_request["payload_sha256"]),
            )
        assert exc_tenant.value.code == "TENANT_ACCESS_DENIED"
        assert SECRET_CAPTION not in exc_tenant.value.message

    # Unauthorized role rejected
    with pytest.raises(AuthorizationError) as exc_role:
        await stub.aresume(
            thread_id=thread_id,
            tenant_context=marketer,
            decision=_decision(paused.approval_request["payload_sha256"], role=Role.APPROVER),
        )
    assert exc_role.value.code == "APPROVER_PERMISSION_REQUIRED"
    assert sink.list_records() == ()

    # Valid async resume executes simulated action exactly once
    resumed = await stub.aresume(
        thread_id=thread_id,
        tenant_context=approver,
        decision=_decision(paused.approval_request["payload_sha256"], role=Role.APPROVER),
    )
    assert resumed.paused is False
    assert resumed.status == "executed_simulated"
    assert resumed.executed_record is not None
    assert resumed.executed_record.external_network_called is False
    assert len(sink.list_records()) == 1

    # Completed checkpoint must retain tenant metadata after resume.
    post_snapshot = await stub._graph.aget_state({"configurable": {"thread_id": thread_id}})
    assert post_snapshot.metadata["organization_id"] == str(approver.organization_id)
    assert post_snapshot.metadata["workspace_id"] == str(approver.workspace_id)
    assert post_snapshot.metadata["workspace_mode"] == approver.workspace_mode.value
    assert post_snapshot.metadata["workflow_kind"] == "approval"

    # Calling aresume again on the already-completed thread must NOT duplicate execution
    resumed_again = await stub.aresume(
        thread_id=thread_id,
        tenant_context=approver,
        decision=_decision(paused.approval_request["payload_sha256"], role=Role.APPROVER),
    )
    assert resumed_again.status == "executed_simulated"
    assert len(sink.list_records()) == 1
