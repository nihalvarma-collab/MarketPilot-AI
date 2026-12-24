"""Async SQLAlchemy 2.0 session management and safe Neon URL normalization.

Credentials and raw DATABASE_URL values are never logged or embedded in error messages.
"""

import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from marketpilot.core.config import Settings
from marketpilot.core.db_guard import resolve_guarded_database_url
from marketpilot.core.errors import ConfigurationError

_ASYNCPG_REMOVED_PARAMS = frozenset({"sslmode", "channel_binding", "target_session_attrs"})
_SUPPORTED_SCHEMES = frozenset(
    {
        "postgres",
        "postgresql",
        "postgresql+asyncpg",
        "postgresql+psycopg",
    }
)


def redact_database_url(raw_url: str) -> str:
    """Mask user/password inside a database URL for safe error or diagnostic display."""
    try:
        parsed = urlsplit(raw_url)
    except ValueError:
        return "[INVALID_DATABASE_URL]"
    host = parsed.hostname or "<host>"
    port = f":{parsed.port}" if parsed.port else ""
    path = parsed.path or ""
    if parsed.username or parsed.password:
        return f"{parsed.scheme}://[REDACTED]@{host}{port}{path}"
    return f"{parsed.scheme}://{host}{port}{path}"


def get_required_database_url(settings: Settings) -> str:
    """Return configured DATABASE_URL or raise a clear ConfigurationError."""
    if settings.database_url is None:
        raise ConfigurationError(
            "DATABASE_URL is not configured. Set it in a local gitignored .env file "
            "before running online database operations.",
            code="DATABASE_URL_MISSING",
        )
    raw = settings.database_url.get_secret_value().strip()
    if not raw:
        raise ConfigurationError(
            "DATABASE_URL is blank. Set a valid PostgreSQL URL before connecting.",
            code="DATABASE_URL_MISSING",
        )
    return raw


def _parse_and_validate_postgres_url(raw_url: str) -> Any:
    cleaned = raw_url.strip()
    if not cleaned:
        raise ConfigurationError(
            "DATABASE_URL is blank.",
            code="DATABASE_URL_MISSING",
        )
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() not in _SUPPORTED_SCHEMES:
        raise ConfigurationError(
            f"Unsupported database URL scheme '{parsed.scheme}'. Expected PostgreSQL URL.",
            code="INVALID_DATABASE_URL",
        )
    if not parsed.hostname:
        raise ConfigurationError(
            "Database URL is missing a hostname.",
            code="INVALID_DATABASE_URL",
        )
    return parsed


def _is_neon_host(hostname: str) -> bool:
    return hostname.lower().endswith(".neon.tech")


def normalize_asyncpg_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Convert a PostgreSQL/Neon URL to ``postgresql+asyncpg://`` plus TLS connect_args.

    asyncpg does not accept libpq query parameters like ``sslmode`` or
    ``channel_binding``; those are translated safely into ``connect_args['ssl']``.
    """
    parsed = _parse_and_validate_postgres_url(raw_url)
    params = parse_qsl(parsed.query, keep_blank_values=True)

    sslmode: str | None = None
    explicit_ssl: str | None = None
    kept_params: list[tuple[str, str]] = []
    for key, value in params:
        lower_key = key.lower()
        if lower_key == "sslmode":
            sslmode = value.lower()
        elif lower_key == "ssl":
            explicit_ssl = value.lower()
            kept_params.append((key, value))
        elif lower_key in _ASYNCPG_REMOVED_PARAMS:
            continue
        else:
            kept_params.append((key, value))

    connect_args: dict[str, Any] = {}
    if explicit_ssl is None:
        if sslmode in {"verify-ca", "verify-full"}:
            connect_args["ssl"] = ssl.create_default_context()
        elif sslmode in {"require", "prefer"} or (
            sslmode is None and _is_neon_host(parsed.hostname)
        ):
            connect_args["ssl"] = "require"
        elif sslmode == "disable":
            connect_args["ssl"] = False

    normalized = urlunsplit(
        ("postgresql+asyncpg", parsed.netloc, parsed.path, urlencode(kept_params), "")
    )
    return normalized, connect_args


def normalize_psycopg_url(raw_url: str) -> str:
    """Convert a PostgreSQL URL to ``postgresql://`` for psycopg / LangGraph checkpointer."""
    parsed = _parse_and_validate_postgres_url(raw_url)
    params = parse_qsl(parsed.query, keep_blank_values=True)
    has_sslmode = any(key.lower() == "sslmode" for key, _ in params)
    if not has_sslmode and _is_neon_host(parsed.hostname):
        params.append(("sslmode", "require"))
    return urlunsplit(("postgresql", parsed.netloc, parsed.path, urlencode(params), ""))


def create_async_engine_from_settings(
    settings: Settings,
    *,
    echo: bool = False,
    pool_pre_ping: bool = True,
    use_null_pool: bool = False,
    pool_size: int | None = None,
    max_overflow: int | None = None,
    pool_recycle: int | None = None,
) -> AsyncEngine:
    """Build a guarded async SQLAlchemy 2.0 engine without initiating a live connection."""
    raw_url = resolve_guarded_database_url(settings, target="default")
    url, connect_args = normalize_asyncpg_url(raw_url)

    engine_kwargs: dict[str, Any] = {
        "echo": echo,
        "connect_args": connect_args,
    }
    if use_null_pool:
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs["pool_pre_ping"] = pool_pre_ping
        engine_kwargs["pool_size"] = (
            pool_size if pool_size is not None else settings.db_pool_size
        )
        engine_kwargs["max_overflow"] = (
            max_overflow if max_overflow is not None else settings.db_max_overflow
        )
        engine_kwargs["pool_recycle"] = (
            pool_recycle if pool_recycle is not None else settings.db_pool_recycle_seconds
        )

    return create_async_engine(url, **engine_kwargs)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async session maker configured for safe async attribute access."""
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@asynccontextmanager
async def session_scope(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession that commits on success and rolls back on exception."""
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
