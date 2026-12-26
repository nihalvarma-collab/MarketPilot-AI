"""Offline API integration tests for Workflows, Content Assets, Approvals, and Crash Recovery."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

from marketpilot.api import create_app
from marketpilot.core.config import Settings
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.demo import BREWNEST_SEED_KEY, create_brewnest_mock_fixtures
from marketpilot.llm import MockLLMProvider
from marketpilot.orchestration import create_in_memory_checkpointer
from marketpilot.services.approval_service import decide_approval
from marketpilot.tools.simulated_sink import SimulatedExecutionSink

from ._fake_db import InMemoryDatabase

STRONG_SECRET = "k3L!mP9xQ5vN1bW7zC4rT8yH2jF6dG0aE"


def _setup():
    db = InMemoryDatabase()
    saver = create_in_memory_checkpointer()
    sink = SimulatedExecutionSink()
    settings = Settings(
        _env_file=None,
        secret_key=STRONG_SECRET,
        cookie_secure=False,
    )
    app = create_app(
        settings,
        enable_db_lifespan=False,
        session_factory_override=db.session_factory,  # type: ignore[arg-type]
        checkpointer_override=saver,
        llm_provider_override=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        sink_override=sink,
    )
    return app, db, saver, sink


def _register(client: TestClient, email: str, org_name: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Tester",
            "organization_name": org_name,
            "workspace_name": f"{org_name} Demo",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_workflow_202_background_execution_outputs_versioning_and_kill_switch() -> None:
    app, _db, _saver, sink = _setup()
    with TestClient(app) as client:
        owner = _register(client, "wf-owner@example.com", "BrewNest Test")
        ws_id = owner["workspace_id"]
        hdr = {"Authorization": f"Bearer {owner['token']['access_token']}"}

        camp = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr,
            json={
                "name": "Cold Brew Launch",
                "objective": "Launch 4-week cold brew starter kit campaign",
                "budget_cap_usd": "500.00",
            },
        )
        camp_id = camp.json()["id"]

        # Queue workflow (202 Accepted; BackgroundTasks executes automatically in TestClient)
        start_resp = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers={**hdr, "Idempotency-Key": "wf-idem-01"},
            json={
                "campaign_goal": "Launch BrewNest Cold Brew Starter Kit for remote workers",
                "budget_usd": "500.00",
                "duration_weeks": 4,
                "include_copywriting": True,
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert start_resp.status_code == 202, start_resp.text
        run_id = start_resp.json()["id"]
        assert start_resp.json()["checkpoint_thread_id"].startswith("mp:org:")
        assert start_resp.json()["is_simulated"] is True

        # Idempotent replay returns same workflow_run ID
        replay = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers={**hdr, "Idempotency-Key": "wf-idem-01"},
            json={
                "campaign_goal": "Launch BrewNest Cold Brew Starter Kit for remote workers",
                "budget_usd": "500.00",
                "duration_weeks": 4,
                "include_copywriting": True,
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert replay.status_code == 202
        assert replay.json()["id"] == run_id

        # Poll completed run, agent runs, outputs, and generated draft assets
        polled = client.get(f"/api/v1/workspaces/{ws_id}/workflows/{run_id}", headers=hdr)
        assert polled.status_code == 200
        assert polled.json()["status"] == "completed"

        agent_runs = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{run_id}/agent-runs",
            headers=hdr,
        )
        assert agent_runs.status_code == 200
        assert len(agent_runs.json()) == 9

        outputs = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{run_id}/outputs",
            headers=hdr,
        )
        assert outputs.status_code == 200
        assert len(outputs.json()) == 9
        strategy_out = next(
            o for o in outputs.json() if o["schema_version"] == "campaign_strategy_v1"
        )
        strategy_plan = strategy_out["payload_json"]["channel_plan"]
        assert sum(float(item["allocated_budget_usd"]) for item in strategy_plan) == 500.0

        assets = client.get(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/assets",
            headers=hdr,
        )
        assert assets.status_code == 200
        # 3 copy + 2 creative + 2 social + 3 email = 10 draft assets
        assert len(assets.json()) == 10
        first_asset = assets.json()[0]
        assert first_asset["status"] == "draft"
        assert first_asset["version"] == 1

        # Immutable v2 versioning
        v2 = client.post(
            f"/api/v1/workspaces/{ws_id}/assets/{first_asset['id']}/versions",
            headers=hdr,
            json={"title": "Edited v2", "body_json": {"headline": "Updated headline"}},
        )
        assert v2.status_code == 201
        assert v2.json()["version"] == 2
        assert v2.json()["parent_asset_id"] == first_asset["id"]
        assert sink.list_records() == ()

        # Workspace kill switch blocks starting new workflow
        client.post(
            f"/api/v1/workspaces/{ws_id}/kill-switch",
            headers=hdr,
            json={"active": True},
        )
        blocked = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers=hdr,
            json={
                "campaign_goal": "Blocked run while kill switch active",
                "budget_usd": "500.00",
                "seed_key": BREWNEST_SEED_KEY,
            },
        )
        assert blocked.status_code == 503
        assert blocked.json()["error"]["code"] == "KILL_SWITCH_ACTIVE"


def test_approval_security_idempotency_rejection_and_crash_recovery() -> None:
    app, db, saver, sink = _setup()
    with TestClient(app) as client:
        owner = _register(client, "ap-owner@example.com", "Approval Org")
        marketer = _register(client, "ap-marketer@example.com", "M Own")
        approver = _register(client, "ap-approver@example.com", "A Own")
        other_owner = _register(client, "ap-other@example.com", "Other Org")

        org_id = owner["organization_id"]
        ws_id = owner["workspace_id"]
        hdr_owner = {"Authorization": f"Bearer {owner['token']['access_token']}"}
        hdr_marketer = {"Authorization": f"Bearer {marketer['token']['access_token']}"}
        hdr_approver = {"Authorization": f"Bearer {approver['token']['access_token']}"}
        hdr_other = {"Authorization": f"Bearer {other_owner['token']['access_token']}"}

        client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=hdr_owner,
            json={"email": "ap-marketer@example.com", "role": "marketer"},
        )
        client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=hdr_owner,
            json={"email": "ap-approver@example.com", "role": "approver"},
        )

        camp_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr_marketer,
            json={"name": "Appr Camp", "objective": "Test approvals", "budget_cap_usd": "500.00"},
        ).json()["id"]
        wf_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers=hdr_marketer,
            json={
                "campaign_goal": "Launch BrewNest approval workflow",
                "budget_usd": "500.00",
                "seed_key": BREWNEST_SEED_KEY,
            },
        ).json()["id"]
        asset_id = client.get(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/assets",
            headers=hdr_marketer,
        ).json()[0]["id"]

        # Create approval request (pauses LangGraph on persistent checkpointer, 0 sink runs)
        req_resp = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}/approvals",
            headers={**hdr_marketer, "Idempotency-Key": "appr-idem-1"},
            json={
                "action_type": "social_post",
                "tool_name": "sim_publish_social",
                "agent_id": "social_media",
                "payload": {"caption": "BrewNest Launch Post"},
                "content_asset_id": asset_id,
            },
        )
        assert req_resp.status_code == 201, req_resp.text
        appr = req_resp.json()
        appr_id = appr["id"]
        payload_hash = appr["payload_sha256"]
        assert appr["status"] == "pending"
        assert sink.list_records() == ()

        # Marketer attempting decider_role smuggling is blocked by RBAC first (403)
        smuggle_unauth = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_marketer,
            json={
                "decision": "approved",
                "expected_payload_sha256": payload_hash,
                "decider_role": "owner",
            },
        )
        assert smuggle_unauth.status_code == 403

        # Even an authorized approver cannot supply decider_role (extra="forbid" -> 422)
        smuggle_auth = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_approver,
            json={
                "decision": "approved",
                "expected_payload_sha256": payload_hash,
                "decider_role": "owner",
            },
        )
        assert smuggle_auth.status_code == 422

        # Marketer cannot approve (403)
        unauth = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_marketer,
            json={"decision": "approved", "expected_payload_sha256": payload_hash},
        )
        assert unauth.status_code == 403

        # Cross-tenant owner cannot approve (403)
        cross = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_other,
            json={"decision": "approved", "expected_payload_sha256": payload_hash},
        )
        assert cross.status_code == 403

        # Hash mismatch rejected (409)
        mismatch = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_approver,
            json={"decision": "approved", "expected_payload_sha256": "0" * 64},
        )
        assert mismatch.status_code == 409
        assert mismatch.json()["error"]["code"] == "APPROVAL_PAYLOAD_MISMATCH"
        assert sink.list_records() == ()

        # Simulate crash between checkpoint resume and DB commit:
        # Step 1: resume executes & commits to checkpointer, then DB commit fails (rolls back!)
        approver_tenant = TenantContext(
            user_id=__import__("uuid").UUID(approver["user"]["id"]),
            organization_id=__import__("uuid").UUID(org_id),
            workspace_id=__import__("uuid").UUID(ws_id),
            role=Role.APPROVER,
            workspace_mode=WorkspaceMode.DEMO,
        )

        async def simulate_crash_then_recover() -> None:
            async with db.session_factory() as s1:
                await decide_approval(
                    s1,
                    tenant=approver_tenant,
                    checkpointer=saver,
                    sink=sink,
                    approval_id=__import__("uuid").UUID(appr_id),
                    decision="approved",
                    expected_payload_sha256=payload_hash,
                    notes="First attempt before crash",
                    correlation_id="corr_crash",
                )
                # Intentionally roll back DB to mimic crash after aresume()!
                await s1.rollback()

        asyncio.run(simulate_crash_then_recover())
        assert len(sink.list_records()) == 1
        # DB still shows 'pending' before retry!
        pending_check = client.get(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}",
            headers=hdr_approver,
        )
        assert pending_check.json()["status"] == "pending"

        # Step 2: retry via HTTP API recovers cleanly with ZERO duplicate sink execution!
        recovered = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_approver,
            json={
                "decision": "approved",
                "expected_payload_sha256": payload_hash,
                "notes": "Recovered after crash",
            },
        )
        assert recovered.status_code == 200, recovered.text
        assert recovered.json()["approval"]["status"] == "approved"
        assert recovered.json()["flow_status"] == "executed_simulated"
        assert recovered.json()["external_network_called"] is False
        assert len(sink.list_records()) == 1

        # Linked asset advanced to simulated_published
        final_asset = client.get(
            f"/api/v1/workspaces/{ws_id}/assets/{asset_id}",
            headers=hdr_approver,
        )
        assert final_asset.json()["status"] == "simulated_published"

        # Repeated identical approve is idempotent (0 extra executions)
        replay_ok = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_approver,
            json={"decision": "approved", "expected_payload_sha256": payload_hash},
        )
        assert replay_ok.status_code == 200
        assert len(sink.list_records()) == 1

        # Conflicting reject on already-approved record fails (409)
        conflict = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{appr_id}/decide",
            headers=hdr_approver,
            json={"decision": "rejected", "expected_payload_sha256": payload_hash},
        )
        assert conflict.status_code == 409

        # Separate rejection flow NEVER executes the sink
        rej_req = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}/approvals",
            headers={**hdr_marketer, "Idempotency-Key": "appr-idem-rej"},
            json={
                "action_type": "email_send",
                "tool_name": "sim_send_email",
                "agent_id": "email_marketing",
                "payload": {"subject": "Rejected draft"},
            },
        ).json()
        rej = client.post(
            f"/api/v1/workspaces/{ws_id}/approvals/{rej_req['id']}/decide",
            headers=hdr_approver,
            json={
                "decision": "rejected",
                "expected_payload_sha256": rej_req["payload_sha256"],
                "notes": "Not on-brand",
            },
        )
        assert rej.status_code == 200
        assert rej.json()["approval"]["status"] == "rejected"
        assert rej.json()["flow_status"] == "rejected"
        assert len(sink.list_records()) == 1  # Still only 1 (from approved social_post)

        # Verify expired approval is persisted as expired even on 409 response
        exp_req = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}/approvals",
            headers={**hdr_marketer, "Idempotency-Key": "appr-idem-exp"},
            json={
                "action_type": "email_send",
                "tool_name": "sim_send_email",
                "agent_id": "email_marketing",
                "payload": {"subject": "Expired draft"},
            },
        ).json()
        future = datetime.now(tz=UTC) + timedelta(days=10)
        with patch("marketpilot.services.approval_service.datetime") as mock_dt:
            mock_dt.now.return_value = future
            exp_resp = client.post(
                f"/api/v1/workspaces/{ws_id}/approvals/{exp_req['id']}/decide",
                headers=hdr_approver,
                json={
                    "decision": "approved",
                    "expected_payload_sha256": exp_req["payload_sha256"],
                },
            )
        assert exp_resp.status_code == 409
        assert exp_resp.json()["error"]["code"] == "APPROVAL_EXPIRED"
        exp_check = client.get(
            f"/api/v1/workspaces/{ws_id}/approvals/{exp_req['id']}",
            headers=hdr_approver,
        )
        assert exp_check.json()["status"] == "expired"
        assert len(sink.list_records()) == 1


def test_concurrent_approval_decisions_serialize_and_prevent_duplicates() -> None:
    from uuid import UUID

    from sqlalchemy.sql.selectable import Select

    from ._fake_db import InMemorySession

    app, db, saver, sink = _setup()
    with TestClient(app) as client:
        owner = _register(client, "conc-owner@example.com", "Concurrent Org")
        ws_id = owner["workspace_id"]
        hdr = {"Authorization": f"Bearer {owner['token']['access_token']}"}
        camp_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr,
            json={"name": "Conc Camp", "objective": "Concurrency check", "budget_cap_usd": "500"},
        ).json()["id"]
        wf_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers=hdr,
            json={
                "campaign_goal": "Launch BrewNest concurrent test",
                "budget_usd": "500.00",
                "seed_key": BREWNEST_SEED_KEY,
            },
        ).json()["id"]
        appr = client.post(
            f"/api/v1/workspaces/{ws_id}/workflows/{wf_id}/approvals",
            headers={**hdr, "Idempotency-Key": "conc-idem-1"},
            json={
                "action_type": "social_post",
                "tool_name": "sim_publish_social",
                "agent_id": "social_media",
                "payload": {"caption": "Single execution only"},
            },
        ).json()

    tenant = TenantContext(
        user_id=UUID(owner["user"]["id"]),
        organization_id=UUID(owner["organization_id"]),
        workspace_id=UUID(ws_id),
        role=Role.OWNER,
        workspace_mode=WorkspaceMode.DEMO,
    )
    for_update_seen: list[bool] = []
    row_lock = asyncio.Lock()

    class _LockingSession(InMemorySession):
        def __init__(self, store: InMemoryDatabase) -> None:
            super().__init__(store)
            self._holds_lock = False

        async def execute(self, stmt):  # type: ignore[override]
            if (
                isinstance(stmt, Select)
                and stmt._for_update_arg is not None
                and not self._holds_lock
            ):
                for_update_seen.append(True)
                await row_lock.acquire()
                self._holds_lock = True
                # Simulate READ COMMITTED snapshot refresh after acquiring row lock.
                import copy

                self._working = copy.deepcopy(self._db.tables)
            return await super().execute(stmt)

        async def _release_if_locked(self) -> None:
            if self._holds_lock:
                self._holds_lock = False
                row_lock.release()

        async def commit(self) -> None:
            await super().commit()
            await self._release_if_locked()

        async def rollback(self) -> None:
            await super().rollback()
            await self._release_if_locked()

        async def __aexit__(self, exc_type, exc, tb) -> None:  # type: ignore[override]
            await self._release_if_locked()
            await super().__aexit__(exc_type, exc, tb)

    async def run_competing() -> list[object]:
        async def attempt(decision: str) -> object:
            async with _LockingSession(db) as session:
                try:
                    _a, res = await decide_approval(
                        session,
                        tenant=tenant,
                        checkpointer=saver,
                        sink=sink,
                        approval_id=UUID(appr["id"]),
                        decision=decision,  # type: ignore[arg-type]
                        expected_payload_sha256=appr["payload_sha256"],
                        notes=f"concurrent-{decision}",
                        correlation_id=f"corr_{decision}",
                    )
                    await session.commit()
                    return res.status
                except Exception as exc:
                    await session.rollback()
                    return getattr(exc, "code", type(exc).__name__)

        return list(await asyncio.gather(attempt("approved"), attempt("rejected")))

    outcomes = asyncio.run(run_competing())
    assert for_update_seen == [True, True]
    assert sorted(str(o) for o in outcomes) == ["APPROVAL_NOT_PENDING", "executed_simulated"]
    assert len(sink.list_records()) == 1
    assert sink.list_records()[0].external_network_called is False


def test_agents_catalog_endpoint_and_workflow_b_seo_merged_fixtures() -> None:
    from marketpilot.demo import BREWNEST_SEO_SEED_KEY

    db = InMemoryDatabase()
    saver = create_in_memory_checkpointer()
    sink = SimulatedExecutionSink()
    settings = Settings(
        _env_file=None,
        secret_key=STRONG_SECRET,
        cookie_secure=False,
    )
    # Uses default merged fixtures (Workflow A $500 + Workflow B $3,000)
    app = create_app(
        settings,
        enable_db_lifespan=False,
        session_factory_override=db.session_factory,  # type: ignore[arg-type]
        checkpointer_override=saver,
        sink_override=sink,
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/agents").status_code == 401

        owner = _register(client, "catalog-owner@example.com", "Catalog Org")
        ws_id = owner["workspace_id"]
        hdr = {"Authorization": f"Bearer {owner['token']['access_token']}"}

        catalog = client.get("/api/v1/agents", headers=hdr)
        assert catalog.status_code == 200
        items = catalog.json()
        assert len(items) == 10
        assert all(item["status"] == "active" for item in items)

        camp_id = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns",
            headers=hdr,
            json={
                "name": "SEO 90-Day Hub",
                "objective": "Grow organic traffic for home brewing guides",
                "budget_cap_usd": "3000.00",
            },
        ).json()["id"]

        seo_run = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers={**hdr, "Idempotency-Key": "seo-wf-01"},
            json={
                "campaign_goal": "Build a 90-day SEO content strategy for BrewNest Coffee",
                "budget_usd": "3000.00",
                "duration_weeks": 12,
                "workflow_intent": "seo_content_strategy",
                "seed_key": BREWNEST_SEO_SEED_KEY,
            },
        )
        assert seo_run.status_code == 202, seo_run.text
        run_id = seo_run.json()["id"]

        polled = client.get(f"/api/v1/workspaces/{ws_id}/workflows/{run_id}", headers=hdr)
        assert polled.json()["status"] == "completed"
        outputs = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{run_id}/outputs",
            headers=hdr,
        ).json()
        assert len(outputs) == 6
        assert any(o["schema_version"] == "seo_keyword_v1" for o in outputs)

        # Mixing $500 budget with $3,000 SEO fixture must STILL fail deterministically.
        bad_mix = client.post(
            f"/api/v1/workspaces/{ws_id}/campaigns/{camp_id}/workflows",
            headers={**hdr, "Idempotency-Key": "seo-bad-mix"},
            json={
                "campaign_goal": "Build a 90-day SEO content strategy",
                "budget_usd": "500.00",
                "duration_weeks": 12,
                "workflow_intent": "seo_content_strategy",
                "seed_key": BREWNEST_SEO_SEED_KEY,
            },
        )
        bad_id = bad_mix.json()["id"]
        bad_polled = client.get(
            f"/api/v1/workspaces/{ws_id}/workflows/{bad_id}",
            headers=hdr,
        ).json()
        assert bad_polled["status"] == "failed"
        assert bad_polled["error_code"] == "BUDGET_TOTAL_MISMATCH"
        assert sink.list_records() == ()
