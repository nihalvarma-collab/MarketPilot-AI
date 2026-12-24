"""Reusable deterministic execution limits, budget checks, and mode guards."""

from decimal import Decimal

from marketpilot.core.errors import (
    BudgetLimitExceededError,
    ConfigurationError,
    KillSwitchActiveError,
    ValidationFailureError,
)
from marketpilot.core.tenant import WorkspaceMode


def check_kill_switch(
    *,
    global_kill_switch: bool,
    workspace_kill_switch: bool,
    workflow_run_id: str | None = None,
) -> None:
    """Raise KillSwitchActiveError when either global or workspace stop is active."""
    if global_kill_switch or workspace_kill_switch:
        scope = "global" if global_kill_switch else "workspace"
        details = {"scope": scope}
        if workflow_run_id is not None:
            details["workflow_run_id"] = workflow_run_id
        raise KillSwitchActiveError(
            "Workflow halted because the kill switch is active.",
            details=details,
        )


def check_step_limit(*, current_steps: int, max_steps: int) -> None:
    """Enforce hard ceiling on orchestrator execution steps."""
    if max_steps < 1:
        raise ValidationFailureError(
            "max_steps must be at least 1.",
            code="INVALID_STEP_LIMIT",
            retryable=False,
        )
    if current_steps >= max_steps:
        raise ValidationFailureError(
            f"Exceeded max agent steps limit ({max_steps}).",
            code="STEP_LIMIT_EXCEEDED",
            details={"current_steps": current_steps, "max_steps": max_steps},
            retryable=False,
        )


def can_retry_attempt(
    *,
    attempt_number: int,
    max_retries: int,
    retryable: bool,
    step_count_after_attempt: int,
    max_steps: int,
) -> bool:
    """Return True only when an error is retryable and both budgets allow retry."""
    max_attempts = max_retries + 1
    return (
        retryable
        and attempt_number < max_attempts
        and step_count_after_attempt < max_steps
    )


def check_workspace_mode_allowed(
    *,
    workspace_mode: WorkspaceMode,
    allow_real_mode: bool = False,
) -> None:
    """Block Real Business Mode execution until Phase 11 enables it explicitly."""
    if workspace_mode == WorkspaceMode.REAL and not allow_real_mode:
        raise ConfigurationError(
            "Real Business Mode execution is not yet enabled (planned for Phase 11). "
            "Use WorkspaceMode.DEMO for Phase 3 workflows.",
            code="REAL_MODE_NOT_ENABLED",
        )


def check_simulated_output_invariant(
    *,
    is_demo: bool,
    output_is_simulated: bool,
) -> None:
    """Ensure Demo Mode workspaces never accept outputs claiming live provenance."""
    if is_demo and not output_is_simulated:
        raise ValidationFailureError(
            "Non-simulated agent output rejected inside Demo Mode workspace.",
            code="NON_SIMULATED_OUTPUT_IN_DEMO",
            retryable=False,
        )


def check_budget_limit(
    *,
    estimated_action_cost_usd: Decimal,
    spent_usd: Decimal,
    budget_cap_usd: Decimal,
    scope: str = "campaign",
) -> None:
    """Hard-stop any action whose estimated cost would exceed the configured cap."""
    if estimated_action_cost_usd < Decimal("0"):
        raise ValidationFailureError(
            "estimated_action_cost_usd cannot be negative.",
            code="INVALID_COST_ESTIMATE",
            retryable=False,
        )
    if spent_usd < Decimal("0") or budget_cap_usd < Decimal("0"):
        raise ValidationFailureError(
            "Budget values cannot be negative.",
            code="INVALID_BUDGET_LIMIT",
            retryable=False,
        )
    projected = spent_usd + estimated_action_cost_usd
    if projected > budget_cap_usd:
        raise BudgetLimitExceededError(
            f"Projected {scope} spend (${projected}) exceeds budget cap (${budget_cap_usd}).",
            details={
                "scope": scope,
                "spent_usd": str(spent_usd),
                "estimated_action_cost_usd": str(estimated_action_cost_usd),
                "budget_cap_usd": str(budget_cap_usd),
            },
        )


def check_token_limit(
    *,
    tokens_used: int,
    estimated_tokens: int,
    max_tokens: int,
) -> None:
    """Hard-stop any LLM call that would exceed the configured token ceiling."""
    if tokens_used < 0 or estimated_tokens < 0 or max_tokens < 1:
        raise ValidationFailureError(
            "Token counts must be non-negative and max_tokens must be >= 1.",
            code="INVALID_TOKEN_LIMIT",
            retryable=False,
        )
    projected = tokens_used + estimated_tokens
    if projected > max_tokens:
        raise BudgetLimitExceededError(
            f"Projected token usage ({projected}) exceeds limit ({max_tokens}).",
            code="TOKEN_LIMIT_EXCEEDED",
            details={
                "tokens_used": tokens_used,
                "estimated_tokens": estimated_tokens,
                "max_tokens": max_tokens,
            },
        )
