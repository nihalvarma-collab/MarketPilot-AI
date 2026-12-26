"""Strict offline tests for LangGraph checkpoint serialization hardening."""

import importlib
import os
import subprocess
import sys

from marketpilot.orchestration import (
    CHECKPOINT_ALLOWED_MSGPACK_MODULES,
    AnalyticsOptimizationOutput,
    AudiencePersonaOutput,
    BrandSafetyReviewOutput,
    CampaignStrategyOutput,
    ContentCopywritingOutput,
    CreativeDirectionOutput,
    EmailMarketingOutput,
    MarketResearchOutput,
    SeoKeywordOutput,
    SocialMediaOutput,
    build_checkpoint_serde,
)
from marketpilot.orchestration.state import WorkflowState


def test_allowed_msgpack_modules_are_stable_and_importable() -> None:
    assert len(CHECKPOINT_ALLOWED_MSGPACK_MODULES) >= 15
    assert len(set(CHECKPOINT_ALLOWED_MSGPACK_MODULES)) == len(
        CHECKPOINT_ALLOWED_MSGPACK_MODULES
    )
    for module_name, attr_name in CHECKPOINT_ALLOWED_MSGPACK_MODULES:
        assert module_name.startswith("marketpilot.")
        assert module_name != "__main__"
        assert "[" not in attr_name
        assert "]" not in attr_name
        module = importlib.import_module(module_name)
        cls = getattr(module, attr_name)
        assert cls.__module__ == module_name
        assert cls.__qualname__ == attr_name

    # Dynamic generic AgentOutput must never be allowlisted directly.
    assert ("marketpilot.agents.base", "AgentOutput") not in CHECKPOINT_ALLOWED_MSGPACK_MODULES


def test_build_checkpoint_serde_disables_pickle_and_restricts_json_modules() -> None:
    serde = build_checkpoint_serde()
    assert serde.pickle_fallback is False
    assert serde._allowed_json_modules is None
    assert serde._allowed_msgpack_modules == set(CHECKPOINT_ALLOWED_MSGPACK_MODULES)


def test_workflow_state_uses_concrete_output_subclasses() -> None:
    annotations = WorkflowState.__annotations__
    assert annotations["research_output"] == (MarketResearchOutput | None)
    assert annotations["audience_output"] == (AudiencePersonaOutput | None)
    assert annotations["seo_output"] == (SeoKeywordOutput | None)
    assert annotations["strategy_output"] == (CampaignStrategyOutput | None)
    assert annotations["copywriting_output"] == (ContentCopywritingOutput | None)
    assert annotations["creative_output"] == (CreativeDirectionOutput | None)
    assert annotations["social_output"] == (SocialMediaOutput | None)
    assert annotations["email_output"] == (EmailMarketingOutput | None)
    assert annotations["brand_safety_output"] == (BrandSafetyReviewOutput | None)
    assert annotations["analytics_output"] == (AnalyticsOptimizationOutput | None)


def test_strict_msgpack_round_trip_and_zero_warnings_in_fresh_process() -> None:
    script = r"""
import asyncio
import warnings
from datetime import UTC, datetime, timedelta

from langgraph.checkpoint.memory import InMemorySaver

from marketpilot.agents.base import AgentOutput
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief
from marketpilot.agents.content_copywriting.schemas import ContentPackage
from marketpilot.agents.market_research.schemas import MarketResearchReport
from marketpilot.core.config import Settings
from marketpilot.core.tenant import Role
from marketpilot.demo import (
    create_brewnest_mock_fixtures,
    create_demo_tenant_context,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)
from marketpilot.llm import MockLLMProvider
from marketpilot.orchestration import (
    ApprovalDecisionInput,
    ApprovalWorkflowStub,
    CampaignStrategyOutput,
    ContentCopywritingOutput,
    FinalWorkflowOutput,
    MarketResearchOutput,
    MasterOrchestrator,
    WorkflowInput,
    WorkflowStatus,
    build_checkpoint_serde,
    build_tenant_thread_id,
)
from marketpilot.tools.policy import ApprovalRecord, compute_payload_sha256
from marketpilot.tools.simulated_sink import SimulatedActionRecord, SimulatedExecutionSink


async def main() -> None:
    serde = build_checkpoint_serde()
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    orch = MasterOrchestrator(llm_provider=provider, settings=settings)

    wf_input = WorkflowInput(
        tenant_context=create_demo_tenant_context(),
        business_profile=get_brewnest_profile(),
        campaign_request=get_default_brewnest_campaign_request(),
        correlation_id="corr_strict_serde",
    )
    raw_state = await orch.get_graph().ainvoke(
        {
            "workflow_run_id": "run_strict_serde",
            "correlation_id": wf_input.correlation_id,
            "workflow_intent": None,
            "planned_agent_sequence": [
                "market_research",
                "campaign_strategy",
                "content_copywriting",
            ],
            "tenant_context": wf_input.tenant_context,
            "business_profile": wf_input.business_profile,
            "campaign_request": wf_input.campaign_request,
            "include_copywriting": True,
            "kill_switch_active": False,
            "max_retries_per_agent": 2,
            "max_agent_steps": 15,
            "status": WorkflowStatus.QUEUED,
            "is_simulated": True,
            "step_count": 0,
            "attempt_counts": {},
            "research_output": None,
            "strategy_output": None,
            "copywriting_output": None,
            "pending_retry_node": None,
            "last_error": None,
            "warnings": [],
            "execution_trace": [],
            "final_output": None,
        },
        config={"recursion_limit": 36},
    )

    assert isinstance(raw_state["research_output"], MarketResearchOutput)
    assert isinstance(raw_state["strategy_output"], CampaignStrategyOutput)
    assert isinstance(raw_state["copywriting_output"], ContentCopywritingOutput)
    assert isinstance(raw_state["final_output"], FinalWorkflowOutput)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        wf_enc, wf_bytes = serde.dumps_typed(raw_state)
        assert wf_enc == "msgpack"
        assert b"__main__" not in wf_bytes
        assert b"AgentOutput[" not in wf_bytes
        wf_loaded = serde.loads_typed((wf_enc, wf_bytes))

    assert caught == []
    assert wf_loaded == raw_state
    assert type(wf_loaded["research_output"]) is MarketResearchOutput
    assert type(wf_loaded["research_output"].payload) is MarketResearchReport
    assert type(wf_loaded["strategy_output"]) is CampaignStrategyOutput
    assert type(wf_loaded["strategy_output"].payload) is CampaignStrategyBrief
    assert type(wf_loaded["copywriting_output"]) is ContentCopywritingOutput
    assert type(wf_loaded["copywriting_output"].payload) is ContentPackage
    assert type(wf_loaded["final_output"]) is FinalWorkflowOutput

    # ApprovalGraphState full round-trip
    base_now = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    payload = {"caption": "BrewNest Cold Brew Reset"}
    payload_hash = compute_payload_sha256(payload)
    approval_state = {
        "thread_id": "thread_serde_01",
        "tenant_context": wf_input.tenant_context,
        "action_type": "social_post",
        "tool_name": "sim_publish_social",
        "agent_id": "social_media",
        "payload": payload,
        "payload_sha256": payload_hash,
        "expires_at": (base_now + timedelta(hours=24)).isoformat(),
        "idempotency_key": "idem_serde_01",
        "global_kill_switch": False,
        "workspace_kill_switch": False,
        "approval_record": ApprovalRecord(
            approval_id="appr_serde_01",
            status="approved",
            payload_sha256=payload_hash,
            decided_by_role=Role.APPROVER,
            expires_at=base_now + timedelta(hours=24),
            is_simulated=True,
        ),
        "status": "executed_simulated",
        "decision_notes": "Approved.",
        "executed_record": SimulatedActionRecord(
            simulated_action_id="sim_serde_01",
            idempotency_key="idem_serde_01",
            action_type="social_post",
            tool_name="sim_publish_social",
            agent_id="social_media",
            workspace_id=str(wf_input.tenant_context.workspace_id),
            payload_sha256=payload_hash,
            payload=payload,
        ),
        "error_code": None,
        "error_message": None,
    }
    ap_enc, ap_bytes = serde.dumps_typed(approval_state)
    assert ap_enc == "msgpack"
    assert b"__main__" not in ap_bytes
    ap_loaded = serde.loads_typed((ap_enc, ap_bytes))
    assert ap_loaded == approval_state
    assert type(ap_loaded["approval_record"]) is ApprovalRecord
    assert type(ap_loaded["executed_record"]) is SimulatedActionRecord

    # ApprovalWorkflowStub pause/resume using strict serde inside InMemorySaver
    sink = SimulatedExecutionSink()
    stub = ApprovalWorkflowStub(sink=sink, checkpointer=InMemorySaver(serde=serde))
    marketer = create_demo_tenant_context(role=Role.MARKETER)
    approver = create_demo_tenant_context(role=Role.APPROVER)
    strict_thread_id = build_tenant_thread_id(marketer, "approval", "thread_strict_approval_01")
    paused = stub.start(
        thread_id=strict_thread_id,
        tenant_context=marketer,
        action_type="social_post",
        tool_name="sim_publish_social",
        agent_id="social_media",
        payload=payload,
        expires_at=base_now + timedelta(hours=24),
    )
    assert paused.paused is True
    assert paused.approval_request is not None
    resumed = stub.resume(
        thread_id=strict_thread_id,
        tenant_context=approver,
        decision=ApprovalDecisionInput(
            decision="approved",
            decider_role=Role.APPROVER,
            expected_payload_sha256=paused.approval_request["payload_sha256"],
            decided_at=base_now + timedelta(minutes=5),
        ),
    )
    assert resumed.status == "executed_simulated"
    assert len(sink.list_records()) == 1

    # Negative security check: unregistered types must NOT be reconstructed.
    unreg_enc, unreg_bytes = serde.dumps_typed(wf_input)
    unreg_loaded = serde.loads_typed((unreg_enc, unreg_bytes))
    assert not isinstance(unreg_loaded, WorkflowInput)

    # Unparameterized generic AgentOutput must NOT be reconstructed either.
    raw_generic = AgentOutput(
        artifact_id="a1",
        agent_id="market_research",
        agent_version="1.0.0",
        payload=raw_state["research_output"].payload,
        is_simulated=True,
        input_tokens=1,
        output_tokens=1,
        estimated_cost_usd=0,
        latency_ms=1,
    )
    gen_enc, gen_bytes = serde.dumps_typed(raw_generic)
    gen_loaded = serde.loads_typed((gen_enc, gen_bytes))
    assert not isinstance(gen_loaded, AgentOutput)

    # Also verify full 10-agent state (FULL_CAMPAIGN + SEO_CONTENT_STRATEGY) round-trips cleanly.
    from marketpilot.demo import (
        create_brewnest_seo_mock_fixtures,
        get_brewnest_seo_campaign_request,
    )
    from marketpilot.orchestration import (
        AnalyticsOptimizationOutput,
        AudiencePersonaOutput,
        BrandSafetyReviewOutput,
        CreativeDirectionOutput,
        EmailMarketingOutput,
        SeoKeywordOutput,
        SocialMediaOutput,
        WorkflowIntent,
    )
    from marketpilot.orchestration.graph import _resolve_agent_sequence

    full_input = WorkflowInput(
        tenant_context=create_demo_tenant_context(),
        business_profile=get_brewnest_profile(),
        campaign_request=get_default_brewnest_campaign_request(),
        correlation_id="corr_strict_full10",
        workflow_intent=WorkflowIntent.FULL_CAMPAIGN,
    )
    full_state = await orch.get_graph().ainvoke(
        {
            "workflow_run_id": "run_strict_full10",
            "correlation_id": full_input.correlation_id,
            "workflow_intent": full_input.workflow_intent,
            "planned_agent_sequence": _resolve_agent_sequence(full_input),
            "tenant_context": full_input.tenant_context,
            "business_profile": full_input.business_profile,
            "campaign_request": full_input.campaign_request,
            "simulated_metrics": [],
            "include_copywriting": True,
            "kill_switch_active": False,
            "max_retries_per_agent": 2,
            "max_agent_steps": 25,
            "status": WorkflowStatus.QUEUED,
            "is_simulated": True,
            "step_count": 0,
            "attempt_counts": {},
            "research_output": None,
            "audience_output": None,
            "seo_output": None,
            "strategy_output": None,
            "copywriting_output": None,
            "creative_output": None,
            "social_output": None,
            "email_output": None,
            "brand_safety_output": None,
            "analytics_output": None,
            "pending_retry_node": None,
            "last_error": None,
            "warnings": [],
            "execution_trace": [],
            "final_output": None,
        },
        config={"recursion_limit": 62},
    )
    assert isinstance(full_state["audience_output"], AudiencePersonaOutput)
    assert isinstance(full_state["creative_output"], CreativeDirectionOutput)
    assert isinstance(full_state["social_output"], SocialMediaOutput)
    assert isinstance(full_state["email_output"], EmailMarketingOutput)
    assert isinstance(full_state["brand_safety_output"], BrandSafetyReviewOutput)
    assert isinstance(full_state["analytics_output"], AnalyticsOptimizationOutput)

    seo_orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_seo_mock_fixtures()),
        settings=settings,
    )
    seo_input = WorkflowInput(
        tenant_context=create_demo_tenant_context(),
        business_profile=get_brewnest_profile(),
        campaign_request=get_brewnest_seo_campaign_request(),
        correlation_id="corr_strict_seo",
        workflow_intent=WorkflowIntent.SEO_CONTENT_STRATEGY,
    )
    seo_state = await seo_orch.get_graph().ainvoke(
        {
            "workflow_run_id": "run_strict_seo",
            "correlation_id": seo_input.correlation_id,
            "workflow_intent": seo_input.workflow_intent,
            "planned_agent_sequence": _resolve_agent_sequence(seo_input),
            "tenant_context": seo_input.tenant_context,
            "business_profile": seo_input.business_profile,
            "campaign_request": seo_input.campaign_request,
            "simulated_metrics": [],
            "include_copywriting": True,
            "kill_switch_active": False,
            "max_retries_per_agent": 2,
            "max_agent_steps": 25,
            "status": WorkflowStatus.QUEUED,
            "is_simulated": True,
            "step_count": 0,
            "attempt_counts": {},
            "research_output": None,
            "audience_output": None,
            "seo_output": None,
            "strategy_output": None,
            "copywriting_output": None,
            "creative_output": None,
            "social_output": None,
            "email_output": None,
            "brand_safety_output": None,
            "analytics_output": None,
            "pending_retry_node": None,
            "last_error": None,
            "warnings": [],
            "execution_trace": [],
            "final_output": None,
        },
        config={"recursion_limit": 62},
    )
    assert isinstance(seo_state["seo_output"], SeoKeywordOutput)

    for state_obj in (full_state, seo_state):
        with warnings.catch_warnings(record=True) as extra_caught:
            warnings.simplefilter("always")
            enc, data = serde.dumps_typed(state_obj)
            assert enc == "msgpack"
            assert b"__main__" not in data
            assert b"AgentOutput[" not in data
            loaded = serde.loads_typed((enc, data))
        assert extra_caught == []
        assert loaded == state_obj

    print("STRICT_SERDE_OK")


asyncio.run(main())
"""
    env = os.environ.copy()
    env["LANGGRAPH_STRICT_MSGPACK"] = "true"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "STRICT_SERDE_OK" in proc.stdout
    assert "unregistered type" not in proc.stderr.lower()
    assert "__main__" not in proc.stderr
    # Confirm unregistered types were explicitly blocked, not silently allowed.
    assert "blocked" in proc.stderr.lower() or proc.stderr == ""
