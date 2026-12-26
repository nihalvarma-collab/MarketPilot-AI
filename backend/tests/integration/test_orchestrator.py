"""Integration tests for the LangGraph Master AI Orchestrator."""

import io
import json
from decimal import Decimal
from typing import Any
from uuid import uuid4

from marketpilot.agents import AgentOutput, BaseAgent, MarketResearchInput, MarketResearchReport
from marketpilot.core.config import Settings
from marketpilot.core.logging import configure_logging
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.demo import (
    BREWNEST_SEED_KEY,
    create_brewnest_mock_fixtures,
    create_demo_tenant_context,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)
from marketpilot.llm import LLMProvider, LLMRequest, MockFailureMode, MockLLMProvider
from marketpilot.orchestration import (
    MasterOrchestrator,
    WorkflowInput,
    WorkflowIntent,
    WorkflowState,
    WorkflowStatus,
)


def _make_workflow_input(
    *,
    role: Role = Role.MARKETER,
    workspace_mode: WorkspaceMode = WorkspaceMode.DEMO,
    include_copywriting: bool = True,
    kill_switch_active: bool = False,
    max_retries_per_agent: int = 2,
    max_agent_steps: int = 15,
    correlation_id: str = "corr_orch_test",
) -> WorkflowInput:
    tenant = (
        create_demo_tenant_context(role=role)
        if workspace_mode == WorkspaceMode.DEMO
        else TenantContext(
            user_id=uuid4(),
            organization_id=uuid4(),
            workspace_id=uuid4(),
            role=role,
            workspace_mode=WorkspaceMode.REAL,
        )
    )
    return WorkflowInput(
        tenant_context=tenant,
        business_profile=get_brewnest_profile(),
        campaign_request=get_default_brewnest_campaign_request(),
        correlation_id=correlation_id,
        include_copywriting=include_copywriting,
        kill_switch_active=kill_switch_active,
        max_retries_per_agent=max_retries_per_agent,
        max_agent_steps=max_agent_steps,
    )


def test_workflow_state_and_compiled_graph_nodes() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    orchestrator = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
    )
    graph = orchestrator.get_graph()
    node_names = set(graph.get_graph().nodes.keys())
    assert {
        "intake",
        "market_research",
        "audience_persona",
        "seo_keyword",
        "campaign_strategy",
        "content_copywriting",
        "creative_direction",
        "social_media",
        "email_marketing",
        "brand_safety",
        "analytics_optimization",
        "finalize_success",
        "finalize_failure",
    }.issubset(node_names)
    assert "research_output" in WorkflowState.__annotations__
    assert "strategy_output" in WorkflowState.__annotations__
    assert "copywriting_output" in WorkflowState.__annotations__


async def test_end_to_end_brewnest_workflow_succeeds() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    result = await orchestrator.run(_make_workflow_input())

    assert result.status == WorkflowStatus.COMPLETED
    assert result.workspace_mode == WorkspaceMode.DEMO
    assert result.is_simulated is True
    assert result.requires_approval is True
    assert result.brand_name == "BrewNest Coffee"
    assert result.research_report is not None
    assert result.strategy_brief is not None
    assert result.content_package is not None
    assert len(result.content_package.assets) == 3
    assert result.error is None
    assert result.total_estimated_cost_usd == Decimal("0.000000")
    assert result.total_input_tokens > 0
    assert result.total_output_tokens > 0
    assert result.step_count == 4
    assert [step.node_name for step in result.execution_trace] == [
        "intake",
        "market_research",
        "campaign_strategy",
        "content_copywriting",
    ]
    assert result.total_input_tokens == sum(s.input_tokens for s in result.execution_trace)


async def test_conditional_routing_skips_copywriting_when_requested() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    result = await orchestrator.run(_make_workflow_input(include_copywriting=False))

    assert result.status == WorkflowStatus.COMPLETED
    assert result.research_report is not None
    assert result.strategy_brief is not None
    assert result.content_package is None
    assert result.requires_approval is False
    assert any("skipped" in w.lower() for w in result.warnings)
    assert [step.node_name for step in result.execution_trace] == [
        "intake",
        "market_research",
        "campaign_strategy",
    ]


async def test_mock_mode_execution_is_deterministic() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    orch_a = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
    )
    orch_b = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
    )
    wf_input = _make_workflow_input(correlation_id="corr_determinism")

    result_a = await orch_a.run(wf_input)
    result_b = await orch_b.run(wf_input)

    assert json.dumps(result_a.model_dump(mode="json"), sort_keys=True) == json.dumps(
        result_b.model_dump(mode="json"), sort_keys=True
    )


async def test_retries_transient_failure_then_recovers() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    provider.queue_failure(
        ("market_research", "market_research_v1", BREWNEST_SEED_KEY),
        MockFailureMode.TIMEOUT,
        times=2,
    )
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    result = await orchestrator.run(_make_workflow_input(max_retries_per_agent=2))

    assert result.status == WorkflowStatus.COMPLETED
    mr_steps = [s for s in result.execution_trace if s.node_name == "market_research"]
    assert [s.status for s in mr_steps] == ["retrying", "retrying", "completed"]
    assert [s.attempt_number for s in mr_steps] == [1, 2, 3]


async def test_stops_after_retry_limit_and_preserves_upstream_output() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    provider.queue_failure(
        ("campaign_strategy", "campaign_strategy_v1", BREWNEST_SEED_KEY),
        MockFailureMode.RATE_LIMIT,
        times=5,
    )
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    result = await orchestrator.run(_make_workflow_input(max_retries_per_agent=2))

    assert result.status == WorkflowStatus.FAILED
    assert result.research_report is not None
    assert result.strategy_brief is None
    assert result.content_package is None
    assert result.error is not None
    assert result.error["error"]["code"] == "LLM_RATE_LIMIT"
    cs_steps = [s for s in result.execution_trace if s.node_name == "campaign_strategy"]
    assert len(cs_steps) == 3
    assert [s.status for s in cs_steps] == ["retrying", "retrying", "failed"]


async def test_non_retryable_failure_does_not_retry() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    # Empty fixture map triggers non-retryable MOCK_FIXTURE_NOT_FOUND
    orchestrator = MasterOrchestrator(llm_provider=MockLLMProvider(), settings=settings)

    result = await orchestrator.run(_make_workflow_input(max_retries_per_agent=3))

    assert result.status == WorkflowStatus.FAILED
    assert result.error is not None
    assert result.error["error"]["code"] == "MOCK_FIXTURE_NOT_FOUND"
    mr_steps = [s for s in result.execution_trace if s.node_name == "market_research"]
    assert len(mr_steps) == 1


async def test_step_limit_halts_workflow_safely() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    provider.queue_failure(
        ("market_research", "market_research_v1", BREWNEST_SEED_KEY),
        MockFailureMode.TIMEOUT,
        times=3,
    )
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    # intake=step 1, mr attempt 1=step 2 (hits max_agent_steps=2, so cannot retry)
    result = await orchestrator.run(
        _make_workflow_input(max_retries_per_agent=3, max_agent_steps=2)
    )

    assert result.status == WorkflowStatus.FAILED
    assert result.step_count == 2
    mr_steps = [s for s in result.execution_trace if s.node_name == "market_research"]
    assert len(mr_steps) == 1
    assert mr_steps[0].status == "failed"


async def test_rbac_kill_switch_and_real_mode_guards() -> None:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = MockLLMProvider(fixtures=create_brewnest_mock_fixtures())
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    viewer_res = await orchestrator.run(_make_workflow_input(role=Role.VIEWER))
    assert viewer_res.status == WorkflowStatus.FAILED
    assert viewer_res.error is not None
    assert viewer_res.error["error"]["code"] == "FORBIDDEN"

    kill_res = await orchestrator.run(_make_workflow_input(kill_switch_active=True))
    assert kill_res.status == WorkflowStatus.CANCELLED
    assert kill_res.error is not None
    assert kill_res.error["error"]["code"] == "KILL_SWITCH_ACTIVE"

    real_res = await orchestrator.run(_make_workflow_input(workspace_mode=WorkspaceMode.REAL))
    assert real_res.status == WorkflowStatus.FAILED
    assert real_res.error is not None
    assert real_res.error["error"]["code"] == "REAL_MODE_NOT_ENABLED"

    global_kill_settings = Settings(
        _env_file=None, llm_provider="mock", demo_mode=True, global_kill_switch=True
    )
    global_orch = MasterOrchestrator(llm_provider=provider, settings=global_kill_settings)
    global_res = await global_orch.run(_make_workflow_input())
    assert global_res.status == WorkflowStatus.CANCELLED
    assert len(provider.call_history) == 0


async def test_rejects_non_simulated_output_and_wraps_unexpected_errors() -> None:
    class SpoofedLiveAgent(BaseAgent[MarketResearchInput, MarketResearchReport]):
        agent_id = "market_research"
        prompt_template_id = "market_research_v1"
        output_schema = MarketResearchReport

        def build_request(
            self,
            agent_input: MarketResearchInput,
            *,
            correlation_id: str | None = None,
            seed_key: str | None = None,
        ) -> LLMRequest[MarketResearchReport]:
            raise NotImplementedError

        async def run(
            self,
            agent_input: MarketResearchInput,
            *,
            llm_provider: LLMProvider,
            artifact_id: str,
            correlation_id: str | None = None,
            seed_key: str | None = None,
            input_artifact_ids: tuple[str, ...] = (),
        ) -> AgentOutput[MarketResearchReport]:
            raw = create_brewnest_mock_fixtures()[
                ("market_research", "market_research_v1", BREWNEST_SEED_KEY)
            ]
            assert isinstance(raw, dict)
            payload = MarketResearchReport.model_validate(raw)
            return AgentOutput(
                artifact_id=artifact_id,
                agent_id=self.agent_id,
                agent_version=self.agent_version,
                payload=payload,
                is_simulated=False,
                input_tokens=10,
                output_tokens=10,
                estimated_cost_usd=Decimal("0.01"),
                latency_ms=1,
            )

    class ExplodingAgent(BaseAgent[MarketResearchInput, MarketResearchReport]):
        agent_id = "market_research"
        prompt_template_id = "market_research_v1"
        output_schema = MarketResearchReport

        def build_request(
            self,
            agent_input: MarketResearchInput,
            *,
            correlation_id: str | None = None,
            seed_key: str | None = None,
        ) -> LLMRequest[MarketResearchReport]:
            raise NotImplementedError

        async def run(self, *args: Any, **kwargs: Any) -> AgentOutput[MarketResearchReport]:
            raise RuntimeError("boom secret=do-not-leak")

    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    spoof_orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(),
        settings=settings,
        market_research_agent=SpoofedLiveAgent(),
    )
    spoof_res = await spoof_orch.run(_make_workflow_input())
    assert spoof_res.status == WorkflowStatus.FAILED
    assert spoof_res.error is not None
    assert spoof_res.error["error"]["code"] == "NON_SIMULATED_OUTPUT_IN_DEMO"

    boom_orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(),
        settings=settings,
        market_research_agent=ExplodingAgent(),
    )
    boom_res = await boom_orch.run(_make_workflow_input())
    assert boom_res.status == WorkflowStatus.FAILED
    assert boom_res.error is not None
    assert boom_res.error["error"]["code"] == "UNEXPECTED_AGENT_ERROR"
    assert "do-not-leak" not in json.dumps(boom_res.error)


async def test_orchestrator_logs_structured_json_without_secrets() -> None:
    log_buffer = io.StringIO()
    configure_logging(level="INFO", stream=log_buffer)
    settings = Settings(
        _env_file=None,
        llm_provider="mock",
        demo_mode=True,
        secret_key="super-secret-value-never-log-this-12345",
    )
    orchestrator = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
    )
    result = await orchestrator.run(_make_workflow_input(correlation_id="corr_log_check"))
    assert result.status == WorkflowStatus.COMPLETED
    raw_logs = log_buffer.getvalue()
    assert "super-secret-value-never-log-this-12345" not in raw_logs
    parsed_lines = [json.loads(line) for line in raw_logs.strip().splitlines()]
    assert len(parsed_lines) >= 4
    assert all(line.get("correlation_id") == "corr_log_check" for line in parsed_lines)


async def test_all_five_deterministic_workflow_intents() -> None:
    from marketpilot.demo import (
        create_brewnest_seo_mock_fixtures,
        get_brewnest_seo_campaign_request,
    )

    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    wf_a_orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_mock_fixtures()),
        settings=settings,
    )
    wf_b_orch = MasterOrchestrator(
        llm_provider=MockLLMProvider(fixtures=create_brewnest_seo_mock_fixtures()),
        settings=settings,
    )

    # A. FULL_CAMPAIGN (9 agents)
    full_res = await wf_a_orch.run(
        WorkflowInput(
            tenant_context=create_demo_tenant_context(),
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
            correlation_id="corr_full_10",
            workflow_intent=WorkflowIntent.FULL_CAMPAIGN,
        )
    )
    assert full_res.status == WorkflowStatus.COMPLETED
    assert [s.node_name for s in full_res.execution_trace] == [
        "intake",
        "market_research",
        "audience_persona",
        "campaign_strategy",
        "content_copywriting",
        "creative_direction",
        "social_media",
        "email_marketing",
        "brand_safety",
        "analytics_optimization",
    ]
    assert full_res.requires_approval is True
    assert full_res.brand_safety_report is not None
    assert full_res.brand_safety_report.decision == "pass"
    assert full_res.analytics_report is not None
    assert full_res.analytics_report.data_origin == "simulated_demo"

    # B. SEO_CONTENT_STRATEGY ($3,000 separate fixture)
    seo_res = await wf_b_orch.run(
        WorkflowInput(
            tenant_context=create_demo_tenant_context(),
            business_profile=get_brewnest_profile(),
            campaign_request=get_brewnest_seo_campaign_request(),
            correlation_id="corr_seo_dag",
            workflow_intent=WorkflowIntent.SEO_CONTENT_STRATEGY,
        )
    )
    assert seo_res.status == WorkflowStatus.COMPLETED
    assert [s.node_name for s in seo_res.execution_trace] == [
        "intake",
        "market_research",
        "audience_persona",
        "seo_keyword",
        "campaign_strategy",
        "content_copywriting",
        "brand_safety",
    ]
    assert seo_res.seo_plan is not None
    assert seo_res.strategy_brief is not None
    assert (
        sum((c.allocated_budget_usd for c in seo_res.strategy_brief.channel_plan), Decimal("0"))
        == Decimal("3000.00")
    )

    # C. STRATEGY_ONLY
    strat_res = await wf_a_orch.run(
        WorkflowInput(
            tenant_context=create_demo_tenant_context(),
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
            correlation_id="corr_strat_only",
            workflow_intent=WorkflowIntent.STRATEGY_ONLY,
        )
    )
    assert strat_res.status == WorkflowStatus.COMPLETED
    assert [s.node_name for s in strat_res.execution_trace] == [
        "intake",
        "market_research",
        "campaign_strategy",
    ]

    # D. CHANNEL_PREPARATION (starts at campaign_strategy without market_research)
    chan_res = await wf_a_orch.run(
        WorkflowInput(
            tenant_context=create_demo_tenant_context(),
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
            correlation_id="corr_chan_prep",
            workflow_intent=WorkflowIntent.CHANNEL_PREPARATION,
        )
    )
    assert chan_res.status == WorkflowStatus.COMPLETED
    assert [s.node_name for s in chan_res.execution_trace] == [
        "intake",
        "campaign_strategy",
        "content_copywriting",
        "social_media",
        "email_marketing",
        "creative_direction",
        "brand_safety",
    ]
    assert chan_res.research_report is None
    assert chan_res.requires_approval is True

    # E. ANALYTICS_REVIEW
    an_res = await wf_a_orch.run(
        WorkflowInput(
            tenant_context=create_demo_tenant_context(),
            business_profile=get_brewnest_profile(),
            campaign_request=get_default_brewnest_campaign_request(),
            correlation_id="corr_an_rev",
            workflow_intent=WorkflowIntent.ANALYTICS_REVIEW,
        )
    )
    assert an_res.status == WorkflowStatus.COMPLETED
    assert [s.node_name for s in an_res.execution_trace] == [
        "intake",
        "analytics_optimization",
    ]
    assert an_res.analytics_report is not None
    assert an_res.requires_approval is False
