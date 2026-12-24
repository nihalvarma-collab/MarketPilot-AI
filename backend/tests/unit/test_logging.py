"""Unit tests for structured JSON logging, correlation IDs, and secret redaction."""

import io
import json
import logging

from marketpilot.core.logging import (
    REDACTED,
    configure_logging,
    redact_sensitive_data,
    redact_sensitive_text,
    reset_correlation_id,
    set_correlation_id,
)


def test_json_formatter_includes_correlation_id_and_redacts_extras() -> None:
    buffer = io.StringIO()
    logger = configure_logging(level="INFO", stream=buffer)

    token = set_correlation_id("req_test_123")
    try:
        logger.info(
            "Starting workflow with Bearer abc.def.ghi",
            extra={
                "workspace_id": "ws-001",
                "google_api_key": "AIzaFakeSecretKey00000000000000",
                "nested": {"password": "hunter2", "safe": "ok"},
            },
        )
    finally:
        reset_correlation_id(token)

    record = json.loads(buffer.getvalue().strip())
    assert record["level"] == "INFO"
    assert record["correlation_id"] == "req_test_123"
    assert "abc.def.ghi" not in record["message"]
    assert REDACTED in record["message"]
    assert record["fields"]["workspace_id"] == "ws-001"
    assert record["fields"]["google_api_key"] == REDACTED
    assert record["fields"]["nested"]["password"] == REDACTED
    assert record["fields"]["nested"]["safe"] == "ok"


def test_redact_sensitive_text_masks_common_secret_patterns() -> None:
    text = (
        "db=postgresql+asyncpg://admin:SuperSecretPass@neon.tech/app "
        "key=AIzaFakeKey123456789012345 "
        "password='my-password'"
    )
    sanitized = redact_sensitive_text(text)
    assert "SuperSecretPass" not in sanitized
    assert "AIzaFakeKey123456789012345" not in sanitized
    assert "my-password" not in sanitized
    assert "admin:[REDACTED]@neon.tech/app" in sanitized


def test_redact_sensitive_data_handles_lists_and_tuples() -> None:
    payload = {
        "items": [{"access_token": "tok_123", "label": "ok"}],
        "pair": ("authorization", "secret=value123"),
    }
    redacted = redact_sensitive_data(payload)
    assert redacted["items"][0]["access_token"] == REDACTED
    assert redacted["items"][0]["label"] == "ok"
    assert "value123" not in redacted["pair"][1]


def test_configure_logging_is_idempotent() -> None:
    buffer_a = io.StringIO()
    buffer_b = io.StringIO()
    configure_logging(level="INFO", stream=buffer_a)
    configure_logging(level="DEBUG", stream=buffer_b)
    root = logging.getLogger()
    json_handlers = [h for h in root.handlers if getattr(h, "_marketpilot_json", False)]
    assert len(json_handlers) == 1
    assert root.level == logging.DEBUG
