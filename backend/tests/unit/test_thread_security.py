"""Unit and security tests for tenant-aware thread IDs and fail-closed resume guards."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from marketpilot.core.errors import (
    AuthorizationError,
    ConfigurationError,
    NotFoundError,
    ValidationFailureError,
)
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.orchestration import (
    ApprovalDecisionInput,
    ApprovalWorkflowStub,
    build_checkpoint_tenant_metadata,
    build_tenant_thread_id,
    parse_tenant_thread_id,
    validate_tenant_thread_id,
    verify_checkpoint_tenant_context,
)
from marketpilot.tools import SimulatedExecutionSink

BASE_NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
SECRET_CAPTION = "TOP_SECRET_TENANT_A_CAMPAIGN_COPY_9981"


def _tenant(
    *,
    role: Role = Role.MARKETER,
    organization_id: Any = None,
    workspace_id: Any = None,
    workspace_mode: WorkspaceMode = WorkspaceMode.DEMO,
) -> TenantContext:
    return TenantContext(
        user_id=uuid4(),
        organization_id=organization_id or uuid4(),
        workspace_id=workspace_id or uuid4(),
        role=role,
        workspace_mode=workspace_mode,
    )


def _start_paused(
    stub: ApprovalWorkflowStub,
    marketer: TenantContext,
    entity_id: str = "appr_01",
) -> tuple[str, str]:
    thread_id = build_tenant_thread_id(marketer, "approval", entity_id)
    paused = stub.start(
        thread_id=thread_id,
        tenant_context=marketer,
        action_type="social_post",
        tool_name="sim_publish_social",
        agent_id="social_media",
        payload={"caption": SECRET_CAPTION},
        expires_at=BASE_NOW + timedelta(hours=24),
    )
    assert paused.paused is True
    assert paused.approval_request is not None
    return thread_id, paused.approval_request["payload_sha256"]


def _decision(payload_sha256: str, role: Role = Role.APPROVER) -> ApprovalDecisionInput:
    return ApprovalDecisionInput(
        decision="approved",
        decider_role=role,
        expected_payload_sha256=payload_sha256,
        approval_id="appr_sec_01",
        notes="Reviewed.",
        decided_at=BASE_NOW + timedelta(minutes=5),
    )


def test_build_and_parse_tenant_thread_id_is_deterministic() -> None:
    tenant = _tenant()
    entity_id = uuid4()
    t1 = build_tenant_thread_id(tenant, "approval", entity_id)
    t2 = build_tenant_thread_id(tenant, "approval", str(entity_id))
    assert t1 == t2
    assert t1 == (
        f"mp:org:{tenant.organization_id}:ws:{tenant.workspace_id}:approval:{entity_id}"
    )
    parsed = parse_tenant_thread_id(t1)
    assert parsed.organization_id == tenant.organization_id
    assert parsed.workspace_id == tenant.workspace_id
    assert parsed.kind == "approval"
    assert parsed.entity_id == str(entity_id)
    assert validate_tenant_thread_id(t1, tenant, expected_kind="approval") == parsed


def test_tampered_and_malformed_thread_ids_are_rejected() -> None:
    tenant = _tenant()
    valid = build_tenant_thread_id(tenant, "approval", "item_01")
    org_str = str(tenant.organization_id)
    flipped_hex = "0" if org_str[0] != "0" else "1"
    tampered_cases: list[Any] = [
        None,
        "",
        "   ",
        "thread_approve_01",
        valid + "\n",
        " " + valid,
        valid + ":extra",
        valid.upper(),
        valid.replace("mp:", "xx:", 1),
        valid.replace(":approval:", ":workflow:"),
        valid.replace(org_str, "not-a-uuid"),
        valid.replace(org_str, flipped_hex + org_str[1:], 1),
        valid + "!",
        build_tenant_thread_id(tenant, "workflow", "item_01"),
    ]
    for bad in tampered_cases:
        with pytest.raises((ValidationFailureError, AuthorizationError)):
            validate_tenant_thread_id(bad, tenant, expected_kind="approval")

    with pytest.raises(ValidationFailureError):
        build_tenant_thread_id(tenant, "bad:kind", "item_01")
    with pytest.raises(ValidationFailureError):
        build_tenant_thread_id(tenant, "approval", "bad:entity")
    with pytest.raises(ValidationFailureError):
        build_tenant_thread_id(tenant, "approval", "item_01 ")


def test_missing_tenant_context_fails_closed() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)
    marketer = _tenant(role=Role.MARKETER)
    thread_id, payload_hash = _start_paused(stub, marketer)

    with pytest.raises(ConfigurationError) as exc1:
        build_tenant_thread_id(None, "approval", "item_01")  # type: ignore[arg-type]
    assert exc1.value.code == "TENANT_CONTEXT_REQUIRED"

    with pytest.raises(ConfigurationError) as exc2:
        stub.start(
            thread_id=thread_id,
            tenant_context=None,  # type: ignore[arg-type]
            action_type="social_post",
            tool_name="sim_publish_social",
            agent_id="social_media",
            payload={"caption": "hi"},
        )
    assert exc2.value.code == "TENANT_CONTEXT_REQUIRED"

    with pytest.raises(ConfigurationError) as exc3:
        stub.resume(
            thread_id=thread_id,
            tenant_context=None,  # type: ignore[arg-type]
            decision=_decision(payload_hash),
        )
    assert exc3.value.code == "TENANT_CONTEXT_REQUIRED"
    assert sink.list_records() == ()


def test_cross_tenant_wrong_org_wrong_ws_and_wrong_mode_are_rejected() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)
    tenant_a = _tenant(role=Role.MARKETER, workspace_mode=WorkspaceMode.DEMO)
    thread_id, payload_hash = _start_paused(stub, tenant_a)

    wrong_org = _tenant(
        role=Role.APPROVER,
        organization_id=uuid4(),
        workspace_id=tenant_a.workspace_id,
        workspace_mode=WorkspaceMode.DEMO,
    )
    wrong_ws = _tenant(
        role=Role.APPROVER,
        organization_id=tenant_a.organization_id,
        workspace_id=uuid4(),
        workspace_mode=WorkspaceMode.DEMO,
    )
    wrong_mode = _tenant(
        role=Role.APPROVER,
        organization_id=tenant_a.organization_id,
        workspace_id=tenant_a.workspace_id,
        workspace_mode=WorkspaceMode.REAL,
    )

    for attacker in (wrong_org, wrong_ws, wrong_mode):
        with pytest.raises(AuthorizationError) as exc:
            stub.resume(
                thread_id=thread_id,
                tenant_context=attacker,
                decision=_decision(payload_hash),
            )
        assert exc.value.code == "TENANT_ACCESS_DENIED"
        assert SECRET_CAPTION not in exc.value.message
        assert str(tenant_a.organization_id) not in exc.value.message
        assert str(tenant_a.workspace_id) not in exc.value.message

    # Cross-tenant start using another tenant's thread ID is also blocked.
    with pytest.raises(AuthorizationError) as start_exc:
        stub.start(
            thread_id=thread_id,
            tenant_context=wrong_org,
            action_type="social_post",
            tool_name="sim_publish_social",
            agent_id="social_media",
            payload={"caption": "hijack"},
        )
    assert start_exc.value.code == "TENANT_ACCESS_DENIED"
    assert sink.list_records() == ()


def test_thread_id_prefix_alone_is_never_trusted_when_checkpoint_tenant_differs() -> None:
    sink = SimulatedExecutionSink()
    saver = InMemorySaver()
    stub = ApprovalWorkflowStub(sink=sink, checkpointer=saver)

    tenant_a = _tenant(role=Role.APPROVER, workspace_mode=WorkspaceMode.DEMO)
    tenant_b = _tenant(role=Role.MARKETER, workspace_mode=WorkspaceMode.DEMO)
    spoofed_thread_id = build_tenant_thread_id(tenant_a, "approval", "spoof_01")

    # Directly persist a checkpoint with Tenant A's thread_id prefix but Tenant B's state/metadata.
    stub._graph.invoke(
        {
            "thread_id": spoofed_thread_id,
            "tenant_context": tenant_b,
            "action_type": "social_post",
            "tool_name": "sim_publish_social",
            "agent_id": "social_media",
            "payload": {"caption": SECRET_CAPTION},
            "expires_at": (BASE_NOW + timedelta(hours=24)).isoformat(),
            "idempotency_key": None,
            "global_kill_switch": False,
            "workspace_kill_switch": False,
        },
        config={
            "configurable": {"thread_id": spoofed_thread_id},
            "metadata": build_checkpoint_tenant_metadata(tenant_b, kind="approval"),
        },
    )

    with pytest.raises(AuthorizationError) as exc:
        stub.resume(
            thread_id=spoofed_thread_id,
            tenant_context=tenant_a,
            decision=_decision("a" * 64),
        )
    assert exc.value.code == "TENANT_ACCESS_DENIED"
    assert SECRET_CAPTION not in exc.value.message
    assert sink.list_records() == ()


def test_missing_or_corrupt_checkpoint_metadata_fails_closed() -> None:
    tenant = _tenant(role=Role.APPROVER)
    thread_id = build_tenant_thread_id(tenant, "approval", "meta_01")
    valid_meta = build_checkpoint_tenant_metadata(tenant, kind="approval")
    valid_values = {"thread_id": thread_id, "tenant_context": tenant}

    with pytest.raises(AuthorizationError) as exc1:
        verify_checkpoint_tenant_context(
            thread_id=thread_id,
            caller_tenant=tenant,
            stored_values={},
            stored_metadata=valid_meta,
            expected_kind="approval",
        )
    assert exc1.value.code == "CHECKPOINT_TENANT_INVALID"

    with pytest.raises(AuthorizationError) as exc2:
        verify_checkpoint_tenant_context(
            thread_id=thread_id,
            caller_tenant=tenant,
            stored_values={"thread_id": thread_id},
            stored_metadata=valid_meta,
            expected_kind="approval",
        )
    assert exc2.value.code == "CHECKPOINT_TENANT_INVALID"

    with pytest.raises(AuthorizationError) as exc3:
        verify_checkpoint_tenant_context(
            thread_id=thread_id,
            caller_tenant=tenant,
            stored_values={"thread_id": "other_thread", "tenant_context": tenant},
            stored_metadata=valid_meta,
            expected_kind="approval",
        )
    assert exc3.value.code == "CHECKPOINT_TENANT_INVALID"

    with pytest.raises(AuthorizationError) as exc4:
        verify_checkpoint_tenant_context(
            thread_id=thread_id,
            caller_tenant=tenant,
            stored_values=valid_values,
            stored_metadata={},
            expected_kind="approval",
        )
    assert exc4.value.code == "TENANT_ACCESS_DENIED"

    with pytest.raises(AuthorizationError) as exc5:
        verify_checkpoint_tenant_context(
            thread_id=thread_id,
            caller_tenant=tenant,
            stored_values=valid_values,
            stored_metadata={**valid_meta, "workspace_mode": "real"},
            expected_kind="approval",
        )
    assert exc5.value.code == "TENANT_ACCESS_DENIED"

    with pytest.raises(AuthorizationError) as exc6:
        verify_checkpoint_tenant_context(
            thread_id=thread_id,
            caller_tenant=tenant,
            stored_values=valid_values,
            stored_metadata=None,
            expected_kind="approval",
        )
    assert exc6.value.code == "CHECKPOINT_TENANT_INVALID"


def test_unauthorized_resume_and_role_spoofing_are_blocked() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)
    marketer = _tenant(role=Role.MARKETER)
    viewer = _tenant(
        role=Role.VIEWER,
        organization_id=marketer.organization_id,
        workspace_id=marketer.workspace_id,
    )
    approver = _tenant(
        role=Role.APPROVER,
        organization_id=marketer.organization_id,
        workspace_id=marketer.workspace_id,
    )
    thread_id, payload_hash = _start_paused(stub, marketer)

    # Viewer cannot resume
    with pytest.raises(AuthorizationError) as viewer_exc:
        stub.resume(
            thread_id=thread_id,
            tenant_context=viewer,
            decision=_decision(payload_hash, role=Role.VIEWER),
        )
    assert viewer_exc.value.code == "APPROVER_PERMISSION_REQUIRED"

    # Marketer cannot escalate by spoofing decider_role=APPROVER
    with pytest.raises(AuthorizationError) as esc_exc:
        stub.resume(
            thread_id=thread_id,
            tenant_context=marketer,
            decision=_decision(payload_hash, role=Role.APPROVER),
        )
    assert esc_exc.value.code == "APPROVER_PERMISSION_REQUIRED"

    # Approver cannot misattribute decision to another role
    with pytest.raises(AuthorizationError) as spoof_exc:
        stub.resume(
            thread_id=thread_id,
            tenant_context=approver,
            decision=_decision(payload_hash, role=Role.OWNER),
        )
    assert spoof_exc.value.code == "APPROVER_ROLE_MISMATCH"
    assert sink.list_records() == ()


def test_missing_checkpoint_and_valid_same_tenant_resume() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)
    marketer = _tenant(role=Role.MARKETER)
    approver = _tenant(
        role=Role.APPROVER,
        organization_id=marketer.organization_id,
        workspace_id=marketer.workspace_id,
    )

    missing_thread = build_tenant_thread_id(approver, "approval", "does_not_exist")
    with pytest.raises(NotFoundError) as missing_exc:
        stub.resume(
            thread_id=missing_thread,
            tenant_context=approver,
            decision=_decision("a" * 64),
        )
    assert missing_exc.value.code == "APPROVAL_THREAD_NOT_FOUND"

    # Valid same-tenant resume still succeeds cleanly after prior failed attempts.
    thread_id, payload_hash = _start_paused(stub, marketer, entity_id="valid_01")
    resumed = stub.resume(
        thread_id=thread_id,
        tenant_context=approver,
        decision=_decision(payload_hash, role=Role.APPROVER),
    )
    assert resumed.paused is False
    assert resumed.status == "executed_simulated"
    assert resumed.executed_record is not None
    assert resumed.executed_record.is_simulated is True
    assert resumed.executed_record.external_network_called is False
    assert len(sink.list_records()) == 1
