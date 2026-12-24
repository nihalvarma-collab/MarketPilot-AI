"""Fail-closed DEV/TEST/PROD database target protection.

Never reveals raw database URLs, usernames, passwords, hostnames, or endpoint
identifiers inside exception messages or diagnostic details.
"""

from typing import Literal
from urllib.parse import SplitResult, urlsplit

from marketpilot.core.config import AppEnv, Settings
from marketpilot.core.errors import ConfigurationError

_SUPPORTED_SCHEMES: frozenset[str] = frozenset(
    {
        "postgres",
        "postgresql",
        "postgresql+asyncpg",
        "postgresql+psycopg",
    }
)


def _parse_url(raw_url: str) -> SplitResult:
    cleaned = raw_url.strip()
    if not cleaned:
        raise ConfigurationError(
            "Database URL is blank or missing.",
            code="DATABASE_URL_MISSING",
        )
    if any(ch in cleaned for ch in ("\r", "\n")):
        raise ConfigurationError(
            "Database URL must be a single line.",
            code="INVALID_DATABASE_URL",
        )
    try:
        parsed = urlsplit(cleaned)
    except ValueError as exc:
        raise ConfigurationError(
            "Database URL could not be parsed.",
            code="INVALID_DATABASE_URL",
        ) from exc
    if parsed.scheme.lower() not in _SUPPORTED_SCHEMES:
        raise ConfigurationError(
            "Unsupported database URL scheme; expected PostgreSQL.",
            code="INVALID_DATABASE_URL",
        )
    if not parsed.hostname:
        raise ConfigurationError(
            "Database URL is missing a hostname.",
            code="INVALID_DATABASE_URL",
        )
    try:
        _ = parsed.port
    except ValueError as exc:
        raise ConfigurationError(
            "Database URL contains an invalid port.",
            code="INVALID_DATABASE_URL",
        ) from exc
    return parsed


def extract_neon_endpoint(raw_url: str) -> tuple[str | None, bool]:
    """Return ``(base_endpoint_id, is_pooled)`` for Neon hosts, else ``(None, False)``."""
    parsed = _parse_url(raw_url)
    host = (parsed.hostname or "").lower()
    if not host.endswith(".neon.tech"):
        return None, False
    raw_ep = host.split(".", 1)[0]
    is_pooled = raw_ep.endswith("-pooler")
    base_ep = raw_ep.removesuffix("-pooler")
    return base_ep, is_pooled


def _same_database_target(url_a: str, url_b: str) -> bool:
    cleaned_a = url_a.strip()
    cleaned_b = url_b.strip()
    if cleaned_a == cleaned_b:
        return True
    parsed_a = _parse_url(cleaned_a)
    parsed_b = _parse_url(cleaned_b)
    ep_a, _ = extract_neon_endpoint(cleaned_a)
    ep_b, _ = extract_neon_endpoint(cleaned_b)
    if ep_a is not None and ep_b is not None:
        return ep_a == ep_b
    host_a = (parsed_a.hostname or "").lower()
    host_b = (parsed_b.hostname or "").lower()
    return (host_a, parsed_a.port, parsed_a.path) == (host_b, parsed_b.port, parsed_b.path)


def validate_database_target(
    target_url: str,
    *,
    app_env: AppEnv,
    expected_endpoint: str | None = None,
    forbidden_url: str | None = None,
    require_neon: bool = False,
    require_direct: bool = False,
) -> None:
    """Validate that a PostgreSQL URL satisfies environment and branch safety rules."""
    del app_env  # Reserved for caller policy context; target checks remain strict.
    parsed = _parse_url(target_url)
    target_base_ep, is_pooled = extract_neon_endpoint(target_url)

    if require_neon and target_base_ep is None:
        raise ConfigurationError(
            "Expected a Neon PostgreSQL endpoint for this operation.",
            code="DB_TARGET_MISMATCH",
        )
    if require_direct and is_pooled:
        raise ConfigurationError(
            "A direct/unpooled Neon endpoint is required for this operation.",
            code="DB_TARGET_POOLED_NOT_ALLOWED",
        )

    if expected_endpoint is not None:
        expected = expected_endpoint.strip().lower()
        if not expected or any(ch.isspace() for ch in expected):
            raise ConfigurationError(
                "Expected database endpoint configuration is invalid.",
                code="DB_TARGET_GUARD_INVALID",
            )
        if target_base_ep is None:
            raise ConfigurationError(
                "Database target does not match the expected Neon endpoint.",
                code="DB_TARGET_MISMATCH",
            )
        raw_ep = (parsed.hostname or "").lower().split(".", 1)[0]
        if expected.endswith("-pooler"):
            matches = raw_ep == expected
        else:
            matches = target_base_ep == expected and not (require_direct and is_pooled)
        if not matches:
            raise ConfigurationError(
                "Database target does not match the expected Neon endpoint.",
                code="DB_TARGET_MISMATCH",
            )

    if (
        forbidden_url is not None
        and forbidden_url.strip()
        and _same_database_target(target_url, forbidden_url)
    ):
        raise ConfigurationError(
            "Database target conflicts with a forbidden environment database.",
            code="DB_TARGET_CONFLICT",
        )


def resolve_guarded_database_url(
    settings: Settings,
    *,
    target: Literal["default", "test"] = "default",
    require_neon: bool = False,
    require_direct: bool = False,
) -> str:
    """Resolve and guard either DEV/runtime ``DATABASE_URL`` or ``TEST_DATABASE_URL``.

    Prevents silent fallback between DEV and TEST branches and fails closed
    whenever ``APP_ENV=test`` lacks an explicit endpoint guard.
    """
    dev_url = settings.database_url.get_secret_value().strip() if settings.database_url else ""
    test_url = (
        settings.test_database_url.get_secret_value().strip()
        if settings.test_database_url
        else ""
    )

    if target == "test":
        if not test_url:
            raise ConfigurationError(
                "TEST_DATABASE_URL is not configured for test database operations.",
                code="TEST_DATABASE_URL_MISSING",
            )
        validate_database_target(
            test_url,
            app_env="test",
            expected_endpoint=settings.expected_db_endpoint,
            forbidden_url=dev_url or None,
            require_neon=require_neon,
            require_direct=require_direct,
        )
        return test_url

    if not dev_url:
        raise ConfigurationError(
            "DATABASE_URL is not configured.",
            code="DATABASE_URL_MISSING",
        )
    if settings.app_env == "test" and settings.expected_db_endpoint is None:
        raise ConfigurationError(
            "EXPECTED_DB_ENDPOINT is required when APP_ENV=test.",
            code="DB_TARGET_GUARD_MISSING",
        )
    forbidden = test_url if settings.app_env == "development" and test_url else None
    validate_database_target(
        dev_url,
        app_env=settings.app_env,
        expected_endpoint=settings.expected_db_endpoint,
        forbidden_url=forbidden,
        require_neon=require_neon,
        require_direct=require_direct,
    )
    return dev_url
