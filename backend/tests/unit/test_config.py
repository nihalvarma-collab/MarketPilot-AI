"""Unit tests for Settings validation and secret handling."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from marketpilot.core.config import Settings


def test_mock_mode_requires_no_api_keys_or_db() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_name == "MarketPilot AI"
    assert settings.app_env == "development"
    assert settings.demo_mode is True
    assert settings.llm_provider == "mock"
    assert settings.is_mock_llm is True
    assert settings.database_url is None
    assert settings.google_api_key is None
    assert settings.secret_key is None


def test_blank_env_placeholders_normalize_to_none() -> None:
    settings = Settings(
        _env_file=None,
        database_url="",
        google_api_key="   ",
        secret_key="",
    )
    assert settings.database_url is None
    assert settings.google_api_key is None
    assert settings.secret_key is None


def test_gemini_mode_requires_google_api_key() -> None:
    with pytest.raises(ValidationError, match="GOOGLE_API_KEY is required"):
        Settings(_env_file=None, llm_provider="gemini")


def test_gemini_mode_accepts_non_empty_api_key_and_masks_repr() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="gemini",
        google_api_key="AIzaTestDummyKeyNotReal1234567890",
    )
    assert settings.is_mock_llm is False
    assert "AIzaTestDummyKeyNotReal1234567890" not in repr(settings)


def test_production_requires_database_url_and_strong_secret_key() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL is required"):
        Settings(_env_file=None, app_env="production", secret_key="x" * 32)

    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="postgresql+asyncpg://user:pass@localhost/db",
            secret_key="too-short",
        )

    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        secret_key="s" * 40,
    )
    assert prod_settings.app_env == "production"
    assert "pass@" not in repr(prod_settings)


def test_guardrail_bounds_are_enforced() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_agent_steps_per_run=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_retries_per_agent=10)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_timeout_seconds=0)


def test_loads_env_example_without_error(monkeypatch: pytest.MonkeyPatch) -> None:
    env_vars = (
        "APP_NAME",
        "APP_ENV",
        "DEMO_MODE",
        "LLM_PROVIDER",
        "DATABASE_URL",
        "GOOGLE_API_KEY",
        "SECRET_KEY",
    )
    for var in env_vars:
        monkeypatch.delenv(var, raising=False)
    env_file = Path(__file__).resolve().parents[3] / ".env.example"
    assert env_file.is_file()
    settings = Settings(_env_file=env_file)
    assert settings.app_name == "MarketPilot AI"
    assert settings.demo_mode is True
    assert settings.llm_provider == "mock"
    assert settings.google_api_key is None
