"""Core infrastructure: configuration, logging, errors, and tenant context."""

from marketpilot.core.config import Settings, get_settings
from marketpilot.core.errors import (
    AuthenticationError,
    ConflictError,
    ErrorCategory,
    MarketPilotError,
    RateLimitError,
)
from marketpilot.core.logging import (
    configure_logging,
    get_correlation_id,
    redact_sensitive_data,
    redact_sensitive_text,
    reset_correlation_id,
    set_correlation_id,
)
from marketpilot.core.tenant import Permission, Role, TenantContext, WorkspaceMode

__all__ = [
    "AuthenticationError",
    "ConflictError",
    "ErrorCategory",
    "MarketPilotError",
    "Permission",
    "RateLimitError",
    "Role",
    "Settings",
    "TenantContext",
    "WorkspaceMode",
    "configure_logging",
    "get_correlation_id",
    "get_settings",
    "redact_sensitive_data",
    "redact_sensitive_text",
    "reset_correlation_id",
    "set_correlation_id",
]
