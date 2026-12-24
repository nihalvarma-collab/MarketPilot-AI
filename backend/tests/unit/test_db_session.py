"""Offline tests for Neon URL normalization, credential redaction, and engine setup."""

import ssl

import pytest

from marketpilot.core.config import Settings
from marketpilot.core.errors import ConfigurationError
from marketpilot.db.session import (
    create_async_engine_from_settings,
    get_required_database_url,
    normalize_asyncpg_url,
    normalize_psycopg_url,
    redact_database_url,
)
from marketpilot.orchestration import (
    create_in_memory_checkpointer,
    open_async_postgres_checkpointer,
    open_sync_postgres_checkpointer,
)


def test_normalize_asyncpg_url_for_neon_and_ssl_modes() -> None:
    neon_url = (
        "postgresql://demo_user:fake_pw@ep-sample.us-east-2.aws.neon.tech/marketpilot"
        "?sslmode=require&channel_binding=require&application_name=mp"
    )
    normalized, connect_args = normalize_asyncpg_url(neon_url)
    assert normalized.startswith("postgresql+asyncpg://")
    assert "sslmode" not in normalized
    assert "channel_binding" not in normalized
    assert "application_name=mp" in normalized
    assert connect_args["ssl"] == "require"

    # Implicit TLS for Neon host when sslmode omitted
    implicit_url, implicit_args = normalize_asyncpg_url(
        "postgres://u:p@ep-cool.neon.tech/db"
    )
    assert implicit_url.startswith("postgresql+asyncpg://")
    assert implicit_args["ssl"] == "require"

    # verify-full builds strict SSLContext
    _, full_args = normalize_asyncpg_url(
        "postgresql://u:p@ep-cool.neon.tech/db?sslmode=verify-full"
    )
    assert isinstance(full_args["ssl"], ssl.SSLContext)

    # Explicit disable
    _, disabled_args = normalize_asyncpg_url(
        "postgresql://u:p@localhost:5432/db?sslmode=disable"
    )
    assert disabled_args["ssl"] is False


def test_normalize_psycopg_url_for_checkpointer() -> None:
    url = normalize_psycopg_url("postgresql+asyncpg://u:p@ep-cool.neon.tech/db")
    assert url.startswith("postgresql://")
    assert "sslmode=require" in url


def test_missing_and_invalid_database_url_errors_without_leaking_secrets() -> None:
    empty_settings = Settings(_env_file=None, database_url=None)
    with pytest.raises(ConfigurationError, match="DATABASE_URL is not configured"):
        get_required_database_url(empty_settings)

    with pytest.raises(ConfigurationError, match="Unsupported database URL scheme"):
        normalize_asyncpg_url("mysql://user:TopSecretPass@host/db")

    redacted = redact_database_url("postgresql://user:TopSecretPass@ep-x.neon.tech:5432/db")
    assert "TopSecretPass" not in redacted
    assert "[REDACTED]@ep-x.neon.tech:5432/db" in redacted


def test_create_async_engine_from_settings_is_lazy_and_offline() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://u:p@ep-sample.neon.tech/db?sslmode=require",
    )
    engine = create_async_engine_from_settings(settings, use_null_pool=True)
    assert engine.dialect.name == "postgresql"
    assert engine.dialect.driver == "asyncpg"


async def test_checkpointer_adapters_fail_cleanly_without_database_url() -> None:
    assert create_in_memory_checkpointer() is not None
    empty_settings = Settings(_env_file=None, database_url=None)

    with pytest.raises(ConfigurationError, match="DATABASE_URL is not configured"):
        async with open_async_postgres_checkpointer(empty_settings):
            pass

    with (
        pytest.raises(ConfigurationError, match="DATABASE_URL is not configured"),
        open_sync_postgres_checkpointer(empty_settings),
    ):
        pass
