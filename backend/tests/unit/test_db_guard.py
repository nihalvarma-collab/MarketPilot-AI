"""Unit tests for fail-closed DEV/TEST/PROD database target protection."""

import pytest

from marketpilot.core.config import Settings
from marketpilot.core.db_guard import (
    extract_neon_endpoint,
    resolve_guarded_database_url,
    validate_database_target,
)
from marketpilot.core.errors import ConfigurationError

DEV_URL = "postgresql://dev_u:dev_secret@ep-devbranch.us-east-2.aws.neon.tech/marketpilot"
TEST_URL = "postgresql://test_u:test_secret@ep-testbranch.us-east-2.aws.neon.tech/marketpilot"
TEST_POOLED_URL = (
    "postgresql://test_u:test_secret@ep-testbranch-pooler.us-east-2.aws.neon.tech/marketpilot"
)


def _assert_no_secrets(message: str) -> None:
    for sensitive in (
        "dev_secret",
        "test_secret",
        "dev_u",
        "test_u",
        "ep-devbranch",
        "ep-testbranch",
        "neon.tech",
        DEV_URL,
        TEST_URL,
    ):
        assert sensitive not in message


def test_extract_neon_endpoint_handles_direct_pooled_and_non_neon() -> None:
    assert extract_neon_endpoint(TEST_URL) == ("ep-testbranch", False)
    assert extract_neon_endpoint(TEST_POOLED_URL) == ("ep-testbranch", True)
    assert extract_neon_endpoint("postgresql://u:p@localhost:5432/db") == (None, False)


def test_validate_database_target_blocks_dev_test_conflicts_without_leaking() -> None:
    # Distinct branch passes
    validate_database_target(
        TEST_URL,
        app_env="test",
        expected_endpoint="ep-testbranch",
        forbidden_url=DEV_URL,
        require_neon=True,
        require_direct=True,
    )

    # Pooled endpoint rejected when direct required
    with pytest.raises(ConfigurationError) as exc_pool:
        validate_database_target(
            TEST_POOLED_URL,
            app_env="test",
            expected_endpoint="ep-testbranch",
            require_direct=True,
        )
    assert exc_pool.value.code == "DB_TARGET_POOLED_NOT_ALLOWED"
    _assert_no_secrets(exc_pool.value.message)

    # Endpoint mismatch rejected without leaking endpoint ID
    with pytest.raises(ConfigurationError) as exc_mismatch:
        validate_database_target(
            DEV_URL,
            app_env="test",
            expected_endpoint="ep-testbranch",
        )
    assert exc_mismatch.value.code == "DB_TARGET_MISMATCH"
    _assert_no_secrets(exc_mismatch.value.message)

    # Pooled alias of forbidden branch is still caught as conflict
    with pytest.raises(ConfigurationError) as exc_conflict:
        validate_database_target(
            TEST_POOLED_URL,
            app_env="test",
            forbidden_url=TEST_URL,
        )
    assert exc_conflict.value.code == "DB_TARGET_CONFLICT"
    _assert_no_secrets(exc_conflict.value.message)

    # Non-Neon rejected when require_neon=True
    with pytest.raises(ConfigurationError) as exc_non_neon:
        validate_database_target(
            "postgresql://u:p@localhost:5432/db",
            app_env="test",
            require_neon=True,
        )
    assert exc_non_neon.value.code == "DB_TARGET_MISMATCH"

    # Malformed / multiline URLs rejected without echoing input
    for bad in ("", "mysql://u:dev_secret@ep-devbranch.neon.tech/db", TEST_URL + "\nextra"):
        with pytest.raises(ConfigurationError) as exc_bad:
            validate_database_target(bad, app_env="test")
        _assert_no_secrets(exc_bad.value.message)


def test_resolve_guarded_database_url_prevents_silent_dev_test_fallback() -> None:
    # target="test" never falls back to DEV DATABASE_URL
    dev_only = Settings(_env_file=None, app_env="development", database_url=DEV_URL)
    with pytest.raises(ConfigurationError) as exc_missing:
        resolve_guarded_database_url(dev_only, target="test")
    assert exc_missing.value.code == "TEST_DATABASE_URL_MISSING"

    # target="test" blocks TEST_DATABASE_URL matching DEV DATABASE_URL
    same_both = Settings(
        _env_file=None,
        app_env="test",
        database_url=DEV_URL,
        test_database_url=DEV_URL,
        expected_db_endpoint="ep-devbranch",
    )
    with pytest.raises(ConfigurationError) as exc_same:
        resolve_guarded_database_url(same_both, target="test")
    assert exc_same.value.code == "DB_TARGET_CONFLICT"
    _assert_no_secrets(exc_same.value.message)

    # Valid distinct TEST target succeeds
    valid_test = Settings(
        _env_file=None,
        app_env="test",
        database_url=DEV_URL,
        test_database_url=TEST_URL,
        expected_db_endpoint="ep-testbranch",
    )
    assert (
        resolve_guarded_database_url(valid_test, target="test", require_direct=True) == TEST_URL
    )

    # APP_ENV=test with target="default" fails closed when EXPECTED_DB_ENDPOINT missing
    unguarded_test = Settings(_env_file=None, app_env="test", database_url=TEST_URL)
    with pytest.raises(ConfigurationError) as exc_guard:
        resolve_guarded_database_url(unguarded_test, target="default")
    assert exc_guard.value.code == "DB_TARGET_GUARD_MISSING"

    # APP_ENV=development refuses DATABASE_URL pointing at TEST_DATABASE_URL
    dev_hits_test = Settings(
        _env_file=None,
        app_env="development",
        database_url=TEST_URL,
        test_database_url=TEST_POOLED_URL,
    )
    with pytest.raises(ConfigurationError) as exc_dev_conflict:
        resolve_guarded_database_url(dev_hits_test, target="default")
    assert exc_dev_conflict.value.code == "DB_TARGET_CONFLICT"
    _assert_no_secrets(exc_dev_conflict.value.message)
