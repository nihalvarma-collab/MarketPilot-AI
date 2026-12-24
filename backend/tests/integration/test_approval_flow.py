"""Integration tests for LangGraph interrupt-based human approval pause/resume."""

from datetime import UTC, datetime, timedelta

from marketpilot.core.tenant import Role
from marketpilot.demo import create_demo_tenant_context
from marketpilot.orchestration import ApprovalDecisionInput, ApprovalWorkflowStub
from marketpilot.tools import SimulatedExecutionSink, compute_payload_sha256

BASE_NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def test_approval_flow_pauses_before_execution_then_resumes_on_valid_approval() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)
    payload = {"channel": "instagram", "caption": "BrewNest Cold Brew Reset"}

    paused = stub.start(
        thread_id="thread_approve_01",
        tenant_context=create_demo_tenant_context(role=Role.MARKETER),
        action_type="social_post",
        tool_name="sim_publish_social",
        agent_id="social_media",
        payload=payload,
        expires_at=BASE_NOW + timedelta(hours=24),
        idempotency_key="ig_appr_01",
    )
    assert paused.paused is True
    assert paused.status == "awaiting_approval"
    assert paused.approval_request is not None
    assert paused.executed_record is None
    # Strictly nothing executes before approval.
    assert sink.list_records() == ()

    resumed = stub.resume(
        thread_id="thread_approve_01",
        decision=ApprovalDecisionInput(
            decision="approved",
            decider_role=Role.APPROVER,
            expected_payload_sha256=paused.approval_request["payload_sha256"],
            approval_id="appr_demo_1",
            notes="Looks on-brand.",
            decided_at=BASE_NOW + timedelta(minutes=10),
        ),
    )
    assert resumed.paused is False
    assert resumed.status == "executed_simulated"
    assert resumed.executed_record is not None
    assert resumed.executed_record.is_simulated is True
    assert resumed.executed_record.external_network_called is False
    assert len(sink.list_records()) == 1


def test_approval_flow_rejection_and_tampering_never_execute() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)
    payload = {"subject": "Summer Coffee Launch"}

    # Rejection path
    paused_reject = stub.start(
        thread_id="thread_reject_01",
        tenant_context=create_demo_tenant_context(role=Role.MARKETER),
        action_type="email_send",
        tool_name="sim_send_email",
        agent_id="email_marketing",
        payload=payload,
        expires_at=BASE_NOW + timedelta(hours=24),
    )
    assert paused_reject.approval_request is not None
    rejected = stub.resume(
        thread_id="thread_reject_01",
        decision=ApprovalDecisionInput(
            decision="rejected",
            decider_role=Role.APPROVER,
            expected_payload_sha256=paused_reject.approval_request["payload_sha256"],
            notes="Please soften subject line.",
            decided_at=BASE_NOW,
        ),
    )
    assert rejected.status == "rejected"
    assert rejected.executed_record is None
    assert sink.list_records() == ()

    # Unauthorized approver (Marketer lacks approve_actions)
    paused_unauth = stub.start(
        thread_id="thread_unauth_01",
        tenant_context=create_demo_tenant_context(role=Role.MARKETER),
        action_type="email_send",
        tool_name="sim_send_email",
        agent_id="email_marketing",
        payload=payload,
        expires_at=BASE_NOW + timedelta(hours=24),
    )
    assert paused_unauth.approval_request is not None
    denied_role = stub.resume(
        thread_id="thread_unauth_01",
        decision=ApprovalDecisionInput(
            decision="approved",
            decider_role=Role.MARKETER,
            expected_payload_sha256=paused_unauth.approval_request["payload_sha256"],
            decided_at=BASE_NOW,
        ),
    )
    assert denied_role.status == "denied"
    assert denied_role.error_code == "APPROVER_PERMISSION_REQUIRED"
    assert sink.list_records() == ()

    # Payload hash mismatch
    paused_hash = stub.start(
        thread_id="thread_hash_01",
        tenant_context=create_demo_tenant_context(role=Role.MARKETER),
        action_type="email_send",
        tool_name="sim_send_email",
        agent_id="email_marketing",
        payload=payload,
        expires_at=BASE_NOW + timedelta(hours=24),
    )
    assert paused_hash.approval_request is not None
    denied_hash = stub.resume(
        thread_id="thread_hash_01",
        decision=ApprovalDecisionInput(
            decision="approved",
            decider_role=Role.APPROVER,
            expected_payload_sha256=compute_payload_sha256({"subject": "Tampered!"}),
            decided_at=BASE_NOW,
        ),
    )
    assert denied_hash.status == "denied"
    assert denied_hash.error_code == "APPROVAL_PAYLOAD_MISMATCH"
    assert sink.list_records() == ()

    # Expired approval
    paused_exp = stub.start(
        thread_id="thread_exp_01",
        tenant_context=create_demo_tenant_context(role=Role.MARKETER),
        action_type="email_send",
        tool_name="sim_send_email",
        agent_id="email_marketing",
        payload=payload,
        expires_at=BASE_NOW + timedelta(minutes=5),
    )
    assert paused_exp.approval_request is not None
    expired = stub.resume(
        thread_id="thread_exp_01",
        decision=ApprovalDecisionInput(
            decision="approved",
            decider_role=Role.APPROVER,
            expected_payload_sha256=paused_exp.approval_request["payload_sha256"],
            decided_at=BASE_NOW + timedelta(hours=1),
        ),
    )
    assert expired.status == "expired"
    assert expired.error_code == "APPROVAL_EXPIRED"
    assert sink.list_records() == ()


def test_approval_flow_blocks_viewer_and_kill_switch_at_start() -> None:
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink)

    viewer_res = stub.start(
        thread_id="thread_viewer_01",
        tenant_context=create_demo_tenant_context(role=Role.VIEWER),
        action_type="social_post",
        tool_name="sim_publish_social",
        agent_id="social_media",
        payload={"caption": "Hi"},
    )
    assert viewer_res.status == "denied"
    assert viewer_res.error_code == "FORBIDDEN"

    kill_res = stub.start(
        thread_id="thread_kill_01",
        tenant_context=create_demo_tenant_context(role=Role.MARKETER),
        action_type="social_post",
        tool_name="sim_publish_social",
        agent_id="social_media",
        payload={"caption": "Hi"},
        workspace_kill_switch=True,
    )
    assert kill_res.status == "cancelled"
    assert kill_res.error_code == "KILL_SWITCH_ACTIVE"
    assert sink.list_records() == ()
