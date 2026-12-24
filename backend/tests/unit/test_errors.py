"""Unit tests for domain errors and standard API error envelopes."""

from marketpilot.core.errors import (
    ApprovalPayloadMismatchError,
    AuthenticationError,
    BudgetLimitExceededError,
    ConflictError,
    ErrorCategory,
    KillSwitchActiveError,
    LLMInvalidResponseError,
    LLMRateLimitError,
    LLMTimeoutError,
    MarketPilotError,
)


def test_error_envelope_shape() -> None:
    err = ApprovalPayloadMismatchError(
        "Content changed after approval.",
        details={"asset_id": "asset-1"},
    )
    envelope = err.to_envelope(correlation_id="req_99")
    assert envelope == {
        "error": {
            "code": "APPROVAL_PAYLOAD_MISMATCH",
            "message": "Content changed after approval.",
            "correlation_id": "req_99",
            "details": {"asset_id": "asset-1"},
        }
    }
    assert err.http_status == 409
    assert err.category == ErrorCategory.POLICY
    assert err.retryable is False


def test_retry_categories() -> None:
    assert LLMTimeoutError("timeout").retryable is True
    assert LLMTimeoutError("timeout").category == ErrorCategory.TRANSIENT
    assert LLMRateLimitError("429").retryable is True
    assert LLMInvalidResponseError("bad json").category == ErrorCategory.VALIDATION
    assert KillSwitchActiveError("paused").retryable is False
    assert BudgetLimitExceededError("cap").retryable is False
    assert MarketPilotError("generic").http_status == 500


def test_auth_and_conflict_error_status_codes() -> None:
    auth_err = AuthenticationError("Invalid credentials.")
    assert auth_err.http_status == 401
    assert auth_err.code == "UNAUTHENTICATED"
    assert auth_err.retryable is False
    assert auth_err.to_envelope(correlation_id="c1")["error"]["code"] == "UNAUTHENTICATED"

    conflict_err = ConflictError("Email already registered.")
    assert conflict_err.http_status == 409
    assert conflict_err.code == "CONFLICT"
    assert conflict_err.retryable is False
