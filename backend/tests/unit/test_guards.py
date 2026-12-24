"""Unit tests for reusable execution limits, budget checks, and safety guards."""

from decimal import Decimal

import pytest

from marketpilot.core.errors import (
    BudgetLimitExceededError,
    ConfigurationError,
    KillSwitchActiveError,
    ValidationFailureError,
)
from marketpilot.core.tenant import WorkspaceMode
from marketpilot.orchestration.guards import (
    can_retry_attempt,
    check_budget_limit,
    check_kill_switch,
    check_simulated_output_invariant,
    check_step_limit,
    check_token_limit,
    check_workspace_mode_allowed,
)


def test_kill_switch_guard() -> None:
    check_kill_switch(global_kill_switch=False, workspace_kill_switch=False)
    with pytest.raises(KillSwitchActiveError):
        check_kill_switch(
            global_kill_switch=True,
            workspace_kill_switch=False,
            workflow_run_id="run_1",
        )
    with pytest.raises(KillSwitchActiveError):
        check_kill_switch(global_kill_switch=False, workspace_kill_switch=True)


def test_step_and_retry_guards() -> None:
    check_step_limit(current_steps=2, max_steps=3)
    with pytest.raises(ValidationFailureError, match="Exceeded max agent steps"):
        check_step_limit(current_steps=3, max_steps=3)
    with pytest.raises(ValidationFailureError, match="at least 1"):
        check_step_limit(current_steps=0, max_steps=0)

    assert (
        can_retry_attempt(
            attempt_number=1,
            max_retries=2,
            retryable=True,
            step_count_after_attempt=2,
            max_steps=5,
        )
        is True
    )
    assert (
        can_retry_attempt(
            attempt_number=3,
            max_retries=2,
            retryable=True,
            step_count_after_attempt=4,
            max_steps=10,
        )
        is False
    )
    assert (
        can_retry_attempt(
            attempt_number=1,
            max_retries=2,
            retryable=False,
            step_count_after_attempt=2,
            max_steps=10,
        )
        is False
    )
    assert (
        can_retry_attempt(
            attempt_number=1,
            max_retries=2,
            retryable=True,
            step_count_after_attempt=5,
            max_steps=5,
        )
        is False
    )


def test_workspace_mode_and_simulated_invariant_guards() -> None:
    check_workspace_mode_allowed(workspace_mode=WorkspaceMode.DEMO)
    with pytest.raises(ConfigurationError, match="not yet enabled"):
        check_workspace_mode_allowed(workspace_mode=WorkspaceMode.REAL)
    check_workspace_mode_allowed(workspace_mode=WorkspaceMode.REAL, allow_real_mode=True)

    check_simulated_output_invariant(is_demo=True, output_is_simulated=True)
    with pytest.raises(ValidationFailureError, match="Non-simulated agent output"):
        check_simulated_output_invariant(is_demo=True, output_is_simulated=False)


def test_budget_and_token_limit_guards() -> None:
    check_budget_limit(
        estimated_action_cost_usd=Decimal("50.00"),
        spent_usd=Decimal("50.00"),
        budget_cap_usd=Decimal("100.00"),
    )
    with pytest.raises(BudgetLimitExceededError):
        check_budget_limit(
            estimated_action_cost_usd=Decimal("0.01"),
            spent_usd=Decimal("100.00"),
            budget_cap_usd=Decimal("100.00"),
        )
    with pytest.raises(ValidationFailureError):
        check_budget_limit(
            estimated_action_cost_usd=Decimal("-1.00"),
            spent_usd=Decimal("0.00"),
            budget_cap_usd=Decimal("10.00"),
        )

    check_token_limit(tokens_used=500, estimated_tokens=500, max_tokens=1000)
    with pytest.raises(BudgetLimitExceededError):
        check_token_limit(tokens_used=900, estimated_tokens=200, max_tokens=1000)
    with pytest.raises(ValidationFailureError):
        check_token_limit(tokens_used=-1, estimated_tokens=10, max_tokens=100)
