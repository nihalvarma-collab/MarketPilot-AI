"""Unit tests for ToolPolicyEngine and SimulatedExecutionSink."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from marketpilot.core.errors import (
    ApprovalPayloadMismatchError,
    ApprovalRequiredError,
    AuthorizationError,
    BudgetLimitExceededError,
    ConfigurationError,
    KillSwitchActiveError,
)
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.demo import create_demo_tenant_context
from marketpilot.tools import (
    ApprovalRecord,
    SimulatedExecutionSink,
    ToolExecutionRequest,
    build_default_tool_policy_engine,
    compute_payload_sha256,
)

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def _real_tenant(role: Role = Role.MARKETER) -> TenantContext:
    return TenantContext(
        user_id=uuid4(),
        organization_id=uuid4(),
        workspace_id=uuid4(),
        role=role,
        workspace_mode=WorkspaceMode.REAL,
    )


def _make_approval(payload: dict[str, object], *, role: Role = Role.APPROVER) -> ApprovalRecord:
    return ApprovalRecord(
        approval_id="appr_001",
        status="approved",
        payload_sha256=compute_payload_sha256(payload),
        decided_by_role=role,
        expires_at=NOW + timedelta(hours=24),
        is_simulated=True,
    )


def test_payload_sha256_is_canonical() -> None:
    assert compute_payload_sha256({"a": 1, "b": 2}) == compute_payload_sha256({"b": 2, "a": 1})


def test_policy_blocks_unauthorized_tools_rbac_kill_switch_budget_and_real_actions() -> None:
    engine = build_default_tool_policy_engine()
    demo_marketer = create_demo_tenant_context(role=Role.MARKETER)
    demo_viewer = create_demo_tenant_context(role=Role.VIEWER)
    payload = {"caption": "Fresh cold brew"}

    # Kill switch
    with pytest.raises(KillSwitchActiveError):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="read_demo_fixtures",
                agent_id="market_research",
                tenant_context=demo_marketer,
                workspace_kill_switch=True,
            ),
            now=NOW,
        )

    # Agent allow-list violation
    with pytest.raises(AuthorizationError, match="not allowed"):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="sim_send_email",
                agent_id="market_research",
                tenant_context=demo_marketer,
            ),
            now=NOW,
        )

    # RBAC violation
    with pytest.raises(AuthorizationError):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="sim_record_draft",
                agent_id="content_copywriting",
                tenant_context=demo_viewer,
            ),
            now=NOW,
        )

    # Register real_publish_social onto a custom registry entry to test mode isolation
    from marketpilot.agents import AgentMetadata, AgentRegistry

    real_registry = AgentRegistry()
    real_registry.register(
        AgentMetadata(
            agent_id="social_media",
            display_name="Social Media",
            status="planned",
            allowed_tools=("real_publish_social", "sim_publish_social"),
        )
    )
    real_engine = build_default_tool_policy_engine(registry=real_registry)
    with pytest.raises(AuthorizationError, match="blocked in Demo Mode"):
        real_engine.evaluate(
            ToolExecutionRequest(
                tool_name="real_publish_social",
                agent_id="social_media",
                tenant_context=demo_marketer,
                payload=payload,
                approval=_make_approval(payload),
            ),
            now=NOW,
        )

    # External real tool disabled by default in Real Mode
    with pytest.raises(ConfigurationError, match="disabled"):
        real_engine.evaluate(
            ToolExecutionRequest(
                tool_name="real_publish_social",
                agent_id="social_media",
                tenant_context=_real_tenant(),
                payload=payload,
                approval=_make_approval(payload),
            ),
            now=NOW,
        )

    # Enabled real engine still enforces active integration & scope
    enabled_engine = build_default_tool_policy_engine(
        registry=real_registry,
        allow_real_execution=True,
    )
    with pytest.raises(AuthorizationError, match="Active integration required"):
        enabled_engine.evaluate(
            ToolExecutionRequest(
                tool_name="real_publish_social",
                agent_id="social_media",
                tenant_context=_real_tenant(),
                payload=payload,
                approval=_make_approval(payload),
            ),
            now=NOW,
        )
    with pytest.raises(AuthorizationError, match="Missing integration scope"):
        enabled_engine.evaluate(
            ToolExecutionRequest(
                tool_name="real_publish_social",
                agent_id="social_media",
                tenant_context=_real_tenant(),
                payload=payload,
                approval=_make_approval(payload),
                has_active_integration=True,
                integration_scopes=frozenset({"social:read"}),
            ),
            now=NOW,
        )

    # Budget limit check
    with pytest.raises(BudgetLimitExceededError):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="sim_publish_social",
                agent_id="social_media",
                tenant_context=demo_marketer,
                payload=payload,
                estimated_cost_usd=Decimal("20.00"),
                spent_usd=Decimal("90.00"),
                budget_cap_usd=Decimal("100.00"),
                approval=_make_approval(payload),
            ),
            now=NOW,
        )


def test_policy_enforces_approval_role_expiry_and_payload_hash() -> None:
    engine = build_default_tool_policy_engine()
    demo_marketer = create_demo_tenant_context(role=Role.MARKETER)
    payload = {"subject": "Launch Day", "body": "Simulated email body."}

    with pytest.raises(ApprovalRequiredError):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="sim_send_email",
                agent_id="email_marketing",
                tenant_context=demo_marketer,
                payload=payload,
            ),
            now=NOW,
        )

    with pytest.raises(AuthorizationError, match="approve_actions"):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="sim_send_email",
                agent_id="email_marketing",
                tenant_context=demo_marketer,
                payload=payload,
                approval=_make_approval(payload, role=Role.MARKETER),
            ),
            now=NOW,
        )

    expired = _make_approval(payload).model_copy(update={"expires_at": NOW - timedelta(minutes=1)})
    with pytest.raises(ApprovalRequiredError, match="expired"):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="sim_send_email",
                agent_id="email_marketing",
                tenant_context=demo_marketer,
                payload=payload,
                approval=expired,
            ),
            now=NOW,
        )

    tampered = {"subject": "CHANGED", "body": "Bait and switch"}
    with pytest.raises(ApprovalPayloadMismatchError):
        engine.evaluate(
            ToolExecutionRequest(
                tool_name="sim_send_email",
                agent_id="email_marketing",
                tenant_context=demo_marketer,
                payload=tampered,
                approval=_make_approval(payload),
            ),
            now=NOW,
        )


def test_simulated_sink_records_safely_and_deduplicates_idempotency() -> None:
    sink = SimulatedExecutionSink()
    demo_marketer = create_demo_tenant_context(role=Role.MARKETER)
    social_payload = {"channel": "instagram", "caption": "BrewNest simulated post"}
    email_payload = {"subject": "BrewNest simulated teaser"}

    # Rejects Real Mode workspace
    with pytest.raises(AuthorizationError, match=r"only be used inside WorkspaceMode\.DEMO"):
        sink.record_analytics_event(
            ToolExecutionRequest(
                tool_name="sim_record_analytics",
                agent_id="analytics_optimization",
                tenant_context=_real_tenant(),
                payload={"event": "click"},
            ),
            now=NOW,
        )

    rec1 = sink.publish_social_post(
        ToolExecutionRequest(
            tool_name="sim_publish_social",
            agent_id="social_media",
            tenant_context=demo_marketer,
            payload=social_payload,
            approval=_make_approval(social_payload),
        ),
        idempotency_key="ig_launch_01",
        now=NOW,
    )
    rec1_dup = sink.publish_social_post(
        ToolExecutionRequest(
            tool_name="sim_publish_social",
            agent_id="social_media",
            tenant_context=demo_marketer,
            payload=social_payload,
            approval=_make_approval(social_payload),
        ),
        idempotency_key="ig_launch_01",
        now=NOW,
    )
    assert rec1 == rec1_dup
    assert rec1.is_simulated is True
    assert rec1.external_network_called is False

    rec2 = sink.send_email(
        ToolExecutionRequest(
            tool_name="sim_send_email",
            agent_id="email_marketing",
            tenant_context=demo_marketer,
            payload=email_payload,
            approval=_make_approval(email_payload),
        ),
        now=NOW,
    )
    rec3 = sink.record_analytics_event(
        ToolExecutionRequest(
            tool_name="sim_record_analytics",
            agent_id="analytics_optimization",
            tenant_context=demo_marketer,
            payload={"metric": "impressions", "value": 1200},
        ),
        now=NOW,
    )
    assert rec2.action_type == "email_send"
    assert rec3.action_type == "analytics_event"
    assert len(sink.list_records()) == 3
