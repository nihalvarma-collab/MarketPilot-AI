"""Structured JSON logging with correlation IDs and secret redaction."""

import json
import logging
import re
import sys
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any, TextIO

REDACTED = "[REDACTED]"

_CORRELATION_ID: ContextVar[str | None] = ContextVar("correlation_id", default=None)

_SENSITIVE_KEY_PARTS: tuple[str, ...] = (
    "api_key",
    "apikey",
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "database_url",
    "credential",
    "private_key",
)

_TEXT_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Bearer tokens
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9\-._~+/]+=*"), r"\1 " + REDACTED),
    # Compact JWTs (header.payload.signature) even without Bearer prefix
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        REDACTED,
    ),
    # Google API keys
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{16,}\b"), REDACTED),
    # PostgreSQL / generic URI passwords (e.g. postgresql+asyncpg://user:pass@host)
    (re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://[^:\s/@]+:)([^@\s]+)(@)"), r"\1" + REDACTED + r"\3"),
    # Inline key=value or key: value secrets
    (
        re.compile(
            r"(?i)\b(api_key|google_api_key|secret_key|jwt_secret|secret|client_secret|password|"
            r"access_token|refresh_token|test_database_url|database_url|token)"
            r"\s*([=:])\s*(['\"]?)[^\s,'\";&}]+\3"
        ),
        r"\1\2" + REDACTED,
    ),
)

_RESERVED_RECORD_KEYS: frozenset[str] = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)


def get_correlation_id() -> str | None:
    """Return the active correlation ID for the current context, if any."""
    return _CORRELATION_ID.get()


def set_correlation_id(correlation_id: str | None) -> Token[str | None]:
    """Set the correlation ID for the current async/thread context."""
    return _CORRELATION_ID.set(correlation_id)


def reset_correlation_id(token: Token[str | None]) -> None:
    """Restore the previous correlation ID using the token from set_correlation_id."""
    _CORRELATION_ID.reset(token)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _SENSITIVE_KEY_PARTS)


def redact_sensitive_text(text: str) -> str:
    """Mask recognizable secret patterns inside free-form log strings."""
    sanitized = text
    for pattern, replacement in _TEXT_REDACTION_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def redact_sensitive_data(value: Any) -> Any:
    """Recursively redact sensitive keys and secret-like strings."""
    if isinstance(value, dict):
        return {
            str(k): (REDACTED if _is_sensitive_key(str(k)) else redact_sensitive_data(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_sensitive_data(item) for item in value]
    if isinstance(value, tuple):
        return [redact_sensitive_data(item) for item in value]
    if isinstance(value, str):
        return redact_sensitive_text(value)
    return value


class JsonLogFormatter(logging.Formatter):
    """Emit structured, secret-redacted single-line JSON log records."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
        }

        correlation_id = get_correlation_id()
        if correlation_id:
            payload["correlation_id"] = correlation_id

        extra_fields = {
            key: redact_sensitive_data(val)
            for key, val in record.__dict__.items()
            if key not in _RESERVED_RECORD_KEYS
        }
        if extra_fields:
            payload["fields"] = extra_fields

        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))

        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(level: str = "INFO", stream: TextIO | None = None) -> logging.Logger:
    """Configure root logging with JSON output idempotently."""
    target_stream = stream if stream is not None else sys.stdout
    root_logger = logging.getLogger()
    root_logger.setLevel(level.upper())

    existing = [
        handler
        for handler in root_logger.handlers
        if getattr(handler, "_marketpilot_json", False)
    ]
    if existing:
        handler = existing[0]
        handler.setLevel(level.upper())
        if isinstance(handler, logging.StreamHandler):
            handler.setStream(target_stream)
        return root_logger

    handler = logging.StreamHandler(target_stream)
    handler.setLevel(level.upper())
    handler.setFormatter(JsonLogFormatter())
    handler._marketpilot_json = True  # type: ignore[attr-defined]

    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    return root_logger
