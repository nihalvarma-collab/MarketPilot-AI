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


def test_phase_7_security_settings_and_cors_validation() -> None:
    s = Settings(
        _env_file=None,
        cors_allowed_origins="http://localhost:3000, https://app.example.com/",
        expected_db_endpoint=" EP-Sample-123 ",
    )
    assert s.cors_allowed_origins == ("http://localhost:3000", "https://app.example.com")
    assert s.expected_db_endpoint == "ep-sample-123"
    assert s.jwt_algorithm == "HS256"
    assert s.cookie_secure is True
    assert s.access_token_expire_minutes == 15

    with pytest.raises(ValidationError, match="cannot include '\\*'"):
        Settings(_env_file=None, cors_allowed_origins=("*",))

    with pytest.raises(ValidationError, match="explicit http\\(s\\) origin"):
        Settings(_env_file=None, cors_allowed_origins=("https://app.example.com/path",))

    with pytest.raises(ValidationError, match="COOKIE_SECURE must be True"):
        Settings(_env_file=None, cookie_samesite="none", cookie_secure=False)

    with pytest.raises(ValidationError, match="COOKIE_SECURE must be True"):
        Settings(
            _env_file=None,
            app_env="staging",
            database_url="postgresql+asyncpg://u:p@localhost/db",
            secret_key="x" * 40,
            cookie_secure=False,
        )

    with pytest.raises(ValidationError, match="CHECKPOINT_POOL_MAX_SIZE"):
        Settings(_env_file=None, checkpoint_pool_min_size=10, checkpoint_pool_max_size=2)


def test_require_jwt_secret_enforces_high_entropy_and_masks_repr() -> None:
    missing = Settings(_env_file=None, secret_key=None)
    with pytest.raises(ValueError, match="SECRET_KEY is required"):
        missing.require_jwt_secret()

    too_short = Settings(_env_file=None, secret_key="short-secret")
    with pytest.raises(ValueError, match="at least 32 bytes"):
        too_short.require_jwt_secret()

    low_entropy = Settings(_env_file=None, secret_key="a" * 48)
    with pytest.raises(ValueError, match="insufficient character diversity"):
        low_entropy.require_jwt_secret()

    placeholder = Settings(_env_file=None, secret_key="changeme-this-is-a-long-placeholder-key")
    with pytest.raises(ValueError, match="placeholder"):
        placeholder.require_jwt_secret()

    strong_val = "r9K!mP2xQ7vL4nB8zW5cT1yH6jF3dG0sA"
    strong = Settings(_env_file=None, secret_key=strong_val)
    assert strong.require_jwt_secret() == strong_val
    assert strong_val not in repr(strong)
