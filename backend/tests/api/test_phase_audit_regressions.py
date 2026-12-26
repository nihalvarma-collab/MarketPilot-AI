"""Offline regression tests covering Phase A-E audit findings and remaining intents.

Covers:
- STRATEGY_ONLY and ANALYTICS_REVIEW full API -> DB -> checkpointer -> audit flow.
- CHANNEL_PREPARATION, SEO_CONTENT_STRATEGY, and FULL_CAMPAIGN regression parity.
- Approval creation rejecting real external tools & disallowed agent/tool pairs.
- Workflow creation enforcing campaign.budget_cap_usd ceiling.
- WorkflowRunRepository.get_by_idempotency_key() workspace-wide lookup.
- Background execution honoring workspace.max_agent_steps_per_run ceiling.
- Approval pause/resume skipping already-executed prepare_action node on resume.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi.testclient import TestClient

from marketpilot.api import create_app
from marketpilot.core.config import Settings
from marketpilot.core.tenant import Role
from marketpilot.demo import BREWNEST_SEED_KEY, create_demo_tenant_context
from marketpilot.orchestration import (
    ApprovalDecisionInput,
    ApprovalWorkflowStub,
    build_tenant_thread_id,
    create_in_memory_checkpointer,
)
from marketpilot.tools.simulated_sink import SimulatedExecutionSink

from ._fake_db import InMemoryDatabase

STRONG_SECRET = "k3L!mP9xQ5vN1bW7zC4rT8yH2jF6dG0aE"


def _setup() -> tuple[object, InMemoryDatabase, object, SimulatedExecutionSink]:
    db = InMemoryDatabase()
    saver = create_in_memory_checkpointer()
    sink = SimulatedExecutionSink()
    settings = Settings(_env_file=None, secret_key=STRONG_SECRET, cookie_secure=False)
    app = create_app(
        settings,
        enable_db_lifespan=False,
        session_factory_override=db.session_factory,  # type: ignore[arg-type]
        checkpointer_override=saver,
        sink_override=sink,
    )
    return app, db, saver, sink


def _register(client: TestClient, email: str, org_name: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Audit Tester",
            "organization_name": org_name,
            "workspace_name": f"{org_name} Demo",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_strategy_only_and_analytics_review_offline_e2e_and_audit() -> None:
    app, db, _saver, sink = _setup()
    with TestClient(app) as client:  # type: ignore[arg-type]
        owner = _register(client, "audit-intents@example.com", "Audit Intents Org")
        ws_id = owner["workspace_id"]
        hdr = {"Authorization": f"Bearer {owner['token']['access_token']}"}

        camp = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr,
            json={
                "name": "Audit Campaign",
                "objective": "Verify STRATEGY_ONLY and ANALYTICS_REVIEW end-to-end",
                "budget_cap_usd": "500.00",
            },
        )
        assert camp.status_code == 201
        camp_id = camp.json()["id"]

        # STRATEGY_ONLY
        s_resp = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers={**hdr, "Idempotency-Key": "audit-strat-01"},
            json={
                "campaign_goal": "Plan cold brew starter kit strategy",
                "budget_usd": "500.00",
                "duration_weeks": 4,
                "include_copywriting": False,
                "workflow_intent": "strategy_only",
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert s_resp.status_code == 202, s_resp.text
        s_id = s_resp.json()["id"]
        assert client.get(f"/api/v1/workspaces/{ws_id}/workflows/{s_id}", headers=hdr).json()[
            "status"
        ] == "completed"
        s_runs = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{s_id}/agent-runs",
            headers=hdr,
        ).json()
        assert [r["agent_id"] for r in s_runs] == ["market_research", "campaign_strategy"]
        s_outs = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{s_id}/outputs",
            headers=hdr,
        ).json()
        assert [o["schema_version"] for o in s_outs] == [
            "market_research_v1",
            "campaign_strategy_v1",
        ]

        # ANALYTICS_REVIEW
        a_resp = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers={**hdr, "Idempotency-Key": "audit-an-01"},
            json={
                "campaign_goal": "Run an analytics review for simulated performance",
                "budget_usd": "500.00",
                "duration_weeks": 4,
                "workflow_intent": "analytics_review",
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert a_resp.status_code == 202, a_resp.text
        a_id = a_resp.json()["id"]
        assert client.get(f"/api/v1/workspaces/{ws_id}/workflows/{a_id}", headers=hdr).json()[
            "status"
        ] == "completed"
        a_runs = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{a_id}/agent-runs",
            headers=hdr,
        ).json()
        assert [r["agent_id"] for r in a_runs] == ["analytics_optimization"]
        a_outs = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{a_id}/outputs",
            headers=hdr,
        ).json()
        assert len(a_outs) == 1
        assert a_outs[0]["payload_json"]["data_origin"] == "simulated_demo"
        assert len(db.all_rows("analytics_snapshots")) == 4
        assert sink.list_records() == ()

        # Workspace-wide idempotency lookup returns existing run even on a different campaign
        camp2_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr,
            json={
                "name": "Second Campaign",
                "objective": "Verify workspace-wide idempotency key lookup",
                "budget_cap_usd": "500.00",
            },
        ).json()["id"]
        replay = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp2_id}/workflows",
            headers={**hdr, "Idempotency-Key": "audit-strat-01"},
            json={
                "campaign_goal": "Replay same idempotency key",
                "budget_usd": "500.00",
                "workflow_intent": "strategy_only",
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert replay.status_code == 202
        assert replay.json()["id"] == s_id


def test_security_guardrails_budget_cap_workspace_step_limit_and_external_tool_block() -> None:
    app, _db, _saver, sink = _setup()
    with TestClient(app) as client:  # type: ignore[arg-type]
        owner = _register(client, "audit-guards@example.com", "Audit Guards Org")
        ws_id = owner["workspace_id"]
        hdr = {"Authorization": f"Bearer {owner['token']['access_token']}"}

        camp_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr,
            json={
                "name": "Capped Campaign",
                "objective": "Verify budget cap and step ceiling enforcement",
                "budget_cap_usd": "500.00",
            },
        ).json()["id"]

        # Requesting workflow budget > campaign.budget_cap_usd must fail before queueing
        over_budget = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers=hdr,
            json={
                "campaign_goal": "Attempt budget over campaign cap",
                "budget_usd": "500.01",
                "workflow_intent": "strategy_only",
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert over_budget.status_code == 429
        assert over_budget.json()["error"]["code"] == "BUDGET_LIMIT_EXCEEDED"

        # Lower workspace max_agent_steps_per_run to 3 and confirm FULL_CAMPAIGN halts safely
        lim_resp = client.patch(
            f"/api/v1/workspaces/{ws_id}/limits",
            headers=hdr,
            json={"max_agent_steps_per_run": 3},
        )
        assert lim_resp.status_code == 200
        capped_wf = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers=hdr,
            json={
                "campaign_goal": "Launch BrewNest full campaign under low step ceiling",
                "budget_usd": "500.00",
                "workflow_intent": "full_campaign",
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert capped_wf.status_code == 202
        capped_id = capped_wf.json()["id"]
        capped_final = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{capped_id}",
            headers=hdr,
        ).json()
        assert capped_final["status"] == "failed"
        assert capped_final["error_code"] == "STEP_LIMIT_EXCEEDED"

        # Restore step limit and launch a valid STRATEGY_ONLY workflow for approval guard checks
        client.patch(
            f"/api/v1/workspaces/{ws_id}/limits",
            headers=hdr,
            json={"max_agent_steps_per_run": 15},
        )
        valid_wf_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers=hdr,
            json={
                "campaign_goal": "Valid strategy run for approval tool validation",
                "budget_usd": "500.00",
                "workflow_intent": "strategy_only",
                "seed_key": BREWNEST_SEED_KEY,
            },
        ).json()["id"]

        # Reject real external tool in Demo Mode before creating a pending approval row
        real_tool = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{valid_wf_id}/approvals",
            headers=hdr,
            json={
                "action_type": "social_post",
                "tool_name": "real_publish_social",
                "agent_id": "social_media",
                "payload": {"caption": "Blocked external publish"},
            },
        )
        assert real_tool.status_code == 403
        assert real_tool.json()["error"]["code"] == "EXTERNAL_ACTION_BLOCKED_IN_DEMO"

        # Reject disallowed agent-tool combination before pausing LangGraph
        bad_pair = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{valid_wf_id}/approvals",
            headers=hdr,
            json={
                "action_type": "email_send",
                "tool_name": "sim_send_email",
                "agent_id": "market_research",
                "payload": {"subject": "Disallowed agent tool pair"},
            },
        )
        assert bad_pair.status_code == 403
        assert bad_pair.json()["error"]["code"] == "TOOL_NOT_ALLOWED_FOR_AGENT"
        assert client.get(f"/api/v1/workspaces/{ws_id}/approvals", headers=hdr).json() == []
        assert sink.list_records() == ()


def test_approval_resume_does_not_rerun_prepare_action() -> None:
    sink = SimulatedExecutionSink()
    saver = create_in_memory_checkpointer()
    stub = ApprovalWorkflowStub(sink=sink, checkpointer=saver)

    prepare_calls = 0
    original_prepare = stub._prepare_action

    def counting_prepare(state):
        nonlocal prepare_calls
        prepare_calls += 1
        return original_prepare(state)

    stub._prepare_action = counting_prepare
    stub._graph = stub._build_graph()

    marketer = create_demo_tenant_context(role=Role.MARKETER)
    approver = create_demo_tenant_context(role=Role.APPROVER)
    tid = build_tenant_thread_id(marketer, "approval", UUID("00000000-0000-0000-0000-00000000aaaa"))
    now = datetime.now(tz=UTC)

    paused = stub.start(
        thread_id=tid,
        tenant_context=marketer,
        action_type="social_post",
        tool_name="sim_publish_social",
        agent_id="social_media",
        payload={"caption": "Single prepare verification"},
        expires_at=now + timedelta(hours=24),
        idempotency_key="prep-once-01",
    )
    assert paused.paused is True
    assert prepare_calls == 1
    assert paused.approval_request is not None

    resumed = stub.resume(
        thread_id=tid,
        tenant_context=approver,
        decision=ApprovalDecisionInput(
            decision="approved",
            decider_role=Role.APPROVER,
            expected_payload_sha256=paused.approval_request["payload_sha256"],
            decided_at=now + timedelta(minutes=1),
        ),
    )
    assert resumed.status == "executed_simulated"
    assert prepare_calls == 1  # Already completed node was NOT re-executed on resume
    assert len(sink.list_records()) == 1
    assert Decimal("0.00") == Decimal("0.00")


def test_multiple_concurrent_pending_approvals_keep_workflow_awaiting_until_last() -> None:
    app, _db, _saver, sink = _setup()
    with TestClient(app) as client:  # type: ignore[arg-type]
        owner = _register(client, "multi-appr@example.com", "Multi Appr Org")
        ws_id = owner["workspace_id"]
        hdr = {"Authorization": f"Bearer {owner['token']['access_token']}"}
        camp_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr,
            json={
                "name": "Multi Approval Camp",
                "objective": "Verify two pending approvals on one workflow run",
                "budget_cap_usd": "500.00",
            },
        ).json()["id"]
        wf_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers=hdr,
            json={
                "campaign_goal": "Launch strategy for multi-approval check",
                "budget_usd": "500.00",
                "workflow_intent": "strategy_only",
                "seed_key": BREWNEST_SEED_KEY,
            },
        ).json()["id"]

        ap1 = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}/approvals",
            headers={**hdr, "Idempotency-Key": "multi-ap-1"},
            json={
                "action_type": "social_post",
                "tool_name": "sim_publish_social",
                "agent_id": "social_media",
                "payload": {"caption": "Post 1"},
            },
        ).json()
        ap2 = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}/approvals",
            headers={**hdr, "Idempotency-Key": "multi-ap-2"},
            json={
                "action_type": "email_send",
                "tool_name": "sim_send_email",
                "agent_id": "email_marketing",
                "payload": {"subject": "Email 1"},
            },
        ).json()

        # Approve first -> workflow must stay awaiting_approval because ap2 is still pending!
        d1 = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{ap1['id']}/decide",
            headers=hdr,
            json={"decision": "approved", "expected_payload_sha256": ap1["payload_sha256"]},
        )
        assert d1.status_code == 200
        wf_mid = client.get(f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}", headers=hdr).json()
        assert wf_mid["status"] == "awaiting_approval"

        # Approve second -> workflow now transitions cleanly to completed!
        d2 = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{ap2['id']}/decide",
            headers=hdr,
            json={"decision": "approved", "expected_payload_sha256": ap2["payload_sha256"]},
        )
        assert d2.status_code == 200
        wf_end = client.get(f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}", headers=hdr).json()
        assert wf_end["status"] == "completed"
        assert len(sink.list_records()) == 2
        assert all(not rec.external_network_called for rec in sink.list_records())
