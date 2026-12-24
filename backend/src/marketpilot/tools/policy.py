"""Deterministic ToolPolicyEngine enforcing permissions, mode, budget, and approvals.

Every check runs in deterministic Python code completely outside LLM prompts.
"""

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.registry import AgentRegistry, build_default_registry
from marketpilot.core.errors import (
    ApprovalPayloadMismatchError,
    ApprovalRequiredError,
    AuthorizationError,
    ConfigurationError,
    NotFoundError,
)
from marketpilot.core.tenant import ROLE_PERMISSIONS, Permission, Role, TenantContext, WorkspaceMode

ApprovalStatus = Literal["pending", "approved", "rejected", "expired", "superseded"]


def compute_payload_sha256(payload: dict[str, Any] | str) -> str:
    """Compute a stable SHA-256 hex digest over canonical JSON or raw text."""
    if isinstance(payload, str):
        serialized = payload.encode("utf-8")
    else:
        serialized = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


class ApprovalRecord(BaseModel):
    """Minimal approval record required for gated tool actions."""

    model_config = ConfigDict(frozen=True)

    approval_id: str = Field(min_length=1, max_length=128)
    status: ApprovalStatus
    payload_sha256: str = Field(min_length=64, max_length=64)
    decided_by_role: Role | None = None
    expires_at: datetime
    is_simulated: bool = True


class ToolDefinition(BaseModel):
    """Policy specification for a single registered tool."""

    model_config = ConfigDict(frozen=True)

    tool_name: str = Field(min_length=2, max_length=64)
    required_permission: Permission
    requires_approval: bool = False
    is_external_side_effect: bool = False
    required_integration_scope: str | None = None
    demo_allowed: bool = True


class ToolExecutionRequest(BaseModel):
    """Request evaluated by ToolPolicyEngine before any tool runs."""

    model_config = ConfigDict(frozen=True)

    tool_name: str = Field(min_length=2, max_length=64)
    agent_id: str = Field(min_length=2, max_length=64)
    tenant_context: TenantContext
    payload: dict[str, Any] = Field(default_factory=dict)
    estimated_cost_usd: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    spent_usd: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    budget_cap_usd: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    global_kill_switch: bool = False
    workspace_kill_switch: bool = False
    approval: ApprovalRecord | None = None
    has_active_integration: bool = False
    integration_scopes: frozenset[str] = frozenset()


class ToolPolicyDecision(BaseModel):
    """Audit-ready result returned when all policy checks pass."""

    model_config = ConfigDict(frozen=True)

    allowed: bool
    tool_name: str
    agent_id: str
    is_simulated: bool
    payload_sha256: str
    checks_passed: tuple[str, ...]
    reason: str = "All deterministic policy checks passed."


class ToolPolicyEngine:
    """Enforces the non-negotiable execution invariants before any tool executes."""

    def __init__(
        self,
        *,
        registry: AgentRegistry,
        tools: dict[str, ToolDefinition],
        allow_real_execution: bool = False,
    ) -> None:
        self._registry = registry
        self._tools = dict(tools)
        self._allow_real_execution = allow_real_execution

    def get_tool(self, tool_name: str) -> ToolDefinition:
        tool = self._tools.get(tool_name)
        if tool is None:
            raise NotFoundError(
                f"Unknown tool '{tool_name}'.",
                code="UNKNOWN_TOOL",
                details={"tool_name": tool_name},
            )
        return tool

    def evaluate(
        self,
        request: ToolExecutionRequest,
        *,
        now: datetime | None = None,
    ) -> ToolPolicyDecision:
        """Validate kill switch, allow-list, RBAC, mode, budget, and approval."""
        # Lazy import avoids circular initialization with orchestration.approval_flow.
        from marketpilot.orchestration.guards import check_budget_limit, check_kill_switch

        current_time = now if now is not None else datetime.now(tz=UTC)
        checks_passed: list[str] = []

        # 1. Kill switches (global & workspace)
        check_kill_switch(
            global_kill_switch=request.global_kill_switch,
            workspace_kill_switch=request.workspace_kill_switch,
        )
        checks_passed.append("kill_switch")

        # 2. Tool exists & agent allow-list check
        tool = self.get_tool(request.tool_name)
        if not self._registry.is_tool_allowed(request.agent_id, request.tool_name):
            raise AuthorizationError(
                f"Agent '{request.agent_id}' is not allowed to invoke tool '{request.tool_name}'.",
                code="TOOL_NOT_ALLOWED_FOR_AGENT",
                details={"agent_id": request.agent_id, "tool_name": request.tool_name},
            )
        checks_passed.append("agent_tool_allowlist")

        # 3. RBAC check
        request.tenant_context.require_permission(tool.required_permission)
        checks_passed.append("rbac_permission")

        # 4. Demo vs Real mode isolation check
        if request.tenant_context.workspace_mode == WorkspaceMode.DEMO:
            if tool.is_external_side_effect or not tool.demo_allowed:
                raise AuthorizationError(
                    f"Real external tool '{tool.tool_name}' is blocked in Demo Mode.",
                    code="EXTERNAL_ACTION_BLOCKED_IN_DEMO",
                    details={"tool_name": tool.tool_name},
                )
        elif tool.is_external_side_effect:
            if not self._allow_real_execution:
                raise ConfigurationError(
                    "Real external execution is disabled (planned for Phase 11).",
                    code="REAL_MODE_NOT_ENABLED",
                    details={"tool_name": tool.tool_name},
                )
            if not request.has_active_integration:
                raise AuthorizationError(
                    f"Active integration required for '{tool.tool_name}'.",
                    code="INTEGRATION_REQUIRED",
                    details={"tool_name": tool.tool_name},
                )
            if (
                tool.required_integration_scope is not None
                and tool.required_integration_scope not in request.integration_scopes
            ):
                raise AuthorizationError(
                    f"Missing integration scope '{tool.required_integration_scope}'.",
                    code="INTEGRATION_SCOPE_MISSING",
                    details={
                        "tool_name": tool.tool_name,
                        "required_scope": tool.required_integration_scope,
                    },
                )
        checks_passed.append("workspace_mode_isolation")

        # 5. Budget cap check
        check_budget_limit(
            estimated_action_cost_usd=request.estimated_cost_usd,
            spent_usd=request.spent_usd,
            budget_cap_usd=request.budget_cap_usd,
        )
        checks_passed.append("budget_limit")

        # 6. Payload-hash-bound approval check
        payload_hash = compute_payload_sha256(request.payload)
        if tool.requires_approval:
            approval = request.approval
            if approval is None or approval.status != "approved":
                raise ApprovalRequiredError(
                    f"Tool '{tool.tool_name}' requires an approved human decision.",
                    details={"tool_name": tool.tool_name},
                )
            if (
                approval.decided_by_role is None
                or Permission.APPROVE_ACTIONS not in ROLE_PERMISSIONS[approval.decided_by_role]
            ):
                raise AuthorizationError(
                    "Approval decision was not made by a role with approve_actions permission.",
                    code="APPROVER_PERMISSION_REQUIRED",
                )
            if approval.expires_at <= current_time:
                raise ApprovalRequiredError(
                    f"Approval '{approval.approval_id}' has expired.",
                    code="APPROVAL_EXPIRED",
                    details={"approval_id": approval.approval_id},
                )
            if approval.payload_sha256 != payload_hash:
                raise ApprovalPayloadMismatchError(
                    "The action payload changed after approval was requested.",
                    details={"approval_id": approval.approval_id},
                )
            checks_passed.append("human_approval")

        return ToolPolicyDecision(
            allowed=True,
            tool_name=tool.tool_name,
            agent_id=request.agent_id,
            is_simulated=request.tenant_context.is_demo or not tool.is_external_side_effect,
            payload_sha256=payload_hash,
            checks_passed=tuple(checks_passed),
        )


def build_default_tool_policy_engine(
    *,
    registry: AgentRegistry | None = None,
    allow_real_execution: bool = False,
) -> ToolPolicyEngine:
    """Create the default policy catalog covering simulated and blocked real tools."""
    resolved_registry = registry if registry is not None else build_default_registry()
    tools = {
        "read_demo_fixtures": ToolDefinition(
            tool_name="read_demo_fixtures",
            required_permission=Permission.READ_WORKSPACE,
            requires_approval=False,
            is_external_side_effect=False,
            demo_allowed=True,
        ),
        "budget_calculator": ToolDefinition(
            tool_name="budget_calculator",
            required_permission=Permission.RUN_CAMPAIGNS,
            requires_approval=False,
            is_external_side_effect=False,
            demo_allowed=True,
        ),
        "brand_safety_check": ToolDefinition(
            tool_name="brand_safety_check",
            required_permission=Permission.RUN_CAMPAIGNS,
            requires_approval=False,
            is_external_side_effect=False,
            demo_allowed=True,
        ),
        "sim_record_draft": ToolDefinition(
            tool_name="sim_record_draft",
            required_permission=Permission.EDIT_ASSETS,
            requires_approval=False,
            is_external_side_effect=False,
            demo_allowed=True,
        ),
        "sim_publish_social": ToolDefinition(
            tool_name="sim_publish_social",
            required_permission=Permission.RUN_CAMPAIGNS,
            requires_approval=True,
            is_external_side_effect=False,
            demo_allowed=True,
        ),
        "sim_send_email": ToolDefinition(
            tool_name="sim_send_email",
            required_permission=Permission.RUN_CAMPAIGNS,
            requires_approval=True,
            is_external_side_effect=False,
            demo_allowed=True,
        ),
        "sim_record_analytics": ToolDefinition(
            tool_name="sim_record_analytics",
            required_permission=Permission.RUN_CAMPAIGNS,
            requires_approval=False,
            is_external_side_effect=False,
            demo_allowed=True,
        ),
        # Catalog entries for future Real Business Mode — blocked by default today.
        "real_publish_social": ToolDefinition(
            tool_name="real_publish_social",
            required_permission=Permission.RUN_CAMPAIGNS,
            requires_approval=True,
            is_external_side_effect=True,
            required_integration_scope="social:write",
            demo_allowed=False,
        ),
        "real_send_email": ToolDefinition(
            tool_name="real_send_email",
            required_permission=Permission.RUN_CAMPAIGNS,
            requires_approval=True,
            is_external_side_effect=True,
            required_integration_scope="email:send",
            demo_allowed=False,
        ),
    }
    return ToolPolicyEngine(
        registry=resolved_registry,
        tools=tools,
        allow_real_execution=allow_real_execution,
    )
