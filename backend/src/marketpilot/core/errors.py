"""Domain exception hierarchy and standard API error envelope mapping."""

from enum import StrEnum
from typing import Any


class ErrorCategory(StrEnum):
    """Error classification controlling retry and escalation behavior."""

    TRANSIENT = "transient"
    VALIDATION = "validation"
    POLICY = "policy"
    PERMANENT = "permanent"


class MarketPilotError(Exception):
    """Base error mapped cleanly to the standard MarketPilot API error envelope."""

    code: str = "INTERNAL_ERROR"
    http_status: int = 500
    category: ErrorCategory = ErrorCategory.PERMANENT
    retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details: dict[str, Any] = dict(details) if details else {}
        if retryable is not None:
            self.retryable = retryable

    def to_envelope(self, *, correlation_id: str | None = None) -> dict[str, Any]:
        """Serialize into the documented API error response shape."""
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "correlation_id": correlation_id,
                "details": self.details,
            }
        }


class ConfigurationError(MarketPilotError):
    code = "CONFIGURATION_ERROR"
    http_status = 500
    category = ErrorCategory.PERMANENT


class ValidationFailureError(MarketPilotError):
    code = "VALIDATION_FAILED"
    http_status = 422
    category = ErrorCategory.VALIDATION
    retryable = True


class AuthenticationError(MarketPilotError):
    code = "UNAUTHENTICATED"
    http_status = 401
    category = ErrorCategory.POLICY


class AuthorizationError(MarketPilotError):
    code = "FORBIDDEN"
    http_status = 403
    category = ErrorCategory.POLICY


class ConflictError(MarketPilotError):
    code = "CONFLICT"
    http_status = 409
    category = ErrorCategory.POLICY


class RateLimitError(MarketPilotError):
    code = "RATE_LIMITED"
    http_status = 429
    category = ErrorCategory.TRANSIENT
    retryable = True


class NotFoundError(MarketPilotError):
    code = "NOT_FOUND"
    http_status = 404
    category = ErrorCategory.PERMANENT


class KillSwitchActiveError(MarketPilotError):
    code = "KILL_SWITCH_ACTIVE"
    http_status = 503
    category = ErrorCategory.POLICY


class BudgetLimitExceededError(MarketPilotError):
    code = "BUDGET_LIMIT_EXCEEDED"
    http_status = 429
    category = ErrorCategory.POLICY


class ApprovalRequiredError(MarketPilotError):
    code = "APPROVAL_REQUIRED"
    http_status = 409
    category = ErrorCategory.POLICY


class ApprovalPayloadMismatchError(MarketPilotError):
    code = "APPROVAL_PAYLOAD_MISMATCH"
    http_status = 409
    category = ErrorCategory.POLICY


class LLMProviderError(MarketPilotError):
    code = "LLM_PROVIDER_ERROR"
    http_status = 502
    category = ErrorCategory.TRANSIENT
    retryable = True


class LLMTimeoutError(LLMProviderError):
    code = "LLM_TIMEOUT"
    http_status = 504
    category = ErrorCategory.TRANSIENT
    retryable = True


class LLMRateLimitError(LLMProviderError):
    code = "LLM_RATE_LIMIT"
    http_status = 429
    category = ErrorCategory.TRANSIENT
    retryable = True


class LLMQuotaExhaustedError(LLMRateLimitError):
    code = "LLM_QUOTA_EXHAUSTED"
    http_status = 429
    category = ErrorCategory.POLICY
    retryable = False


class LLMAuthenticationError(LLMProviderError):
    # Use 502 (not 401) so frontend auth interceptors never mistake provider
    # API-key errors for an expired MarketPilot user JWT session.
    code = "LLM_AUTHENTICATION_FAILED"
    http_status = 502
    category = ErrorCategory.PERMANENT
    retryable = False


class LLMInvalidResponseError(LLMProviderError):
    code = "LLM_INVALID_RESPONSE"
    http_status = 502
    category = ErrorCategory.VALIDATION
    retryable = True
