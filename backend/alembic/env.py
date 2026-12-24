"""Async Alembic environment reading DATABASE_URL strictly from Settings.

Never hardcodes credentials and excludes LangGraph checkpointer tables from
domain model autogeneration.
"""

import asyncio
from logging.config import fileConfig
from typing import Any

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from marketpilot.core.config import get_settings
from marketpilot.core.db_guard import resolve_guarded_database_url
from marketpilot.db import models as _models  # noqa: F401 — registers all 15 tables
from marketpilot.db.base import LANGGRAPH_CHECKPOINT_TABLES, Base
from marketpilot.db.session import normalize_asyncpg_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def include_object(
    object_: Any,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: Any,
) -> bool:
    """Keep LangGraph checkpointer tables out of domain migration autogeneration."""
    del object_, reflected, compare_to
    return not (type_ == "table" and name in LANGGRAPH_CHECKPOINT_TABLES)


def run_migrations_offline() -> None:
    """Emit PostgreSQL DDL without requiring a live connection or DATABASE_URL."""
    context.configure(
        url="postgresql+asyncpg://",
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run online migrations using a guarded direct/non-pooled NullPool async connection."""
    settings = get_settings()
    raw_url = resolve_guarded_database_url(
        settings,
        target="default",
        require_direct=True,
    )
    url, connect_args = normalize_asyncpg_url(raw_url)

    connectable = create_async_engine(
        url,
        poolclass=NullPool,
        connect_args=connect_args,
    )
    try:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
