"""PostgreSQL checkpointer interface preparing to replace InMemorySaver.

Status:
    Interface and connection adapter are implemented for the installed
    ``langgraph-checkpoint-postgres==3.3.0`` API (``AsyncPostgresSaver`` /
    ``PostgresSaver`` using ``psycopg[binary]``).

    Live PostgreSQL pause/resume persistence has NOT yet been verified because
    no Neon Cloud DATABASE_URL is connected during Phase 6 Step 1 (offline).
"""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from marketpilot.core.config import Settings
from marketpilot.db.session import get_required_database_url, normalize_psycopg_url


def create_in_memory_checkpointer() -> BaseCheckpointSaver[Any]:
    """Return an offline InMemorySaver for unit tests and local Demo Mode."""
    return InMemorySaver()


@asynccontextmanager
async def open_async_postgres_checkpointer(
    settings: Settings,
    *,
    run_setup: bool = False,
) -> AsyncIterator[AsyncPostgresSaver]:
    """Open an ``AsyncPostgresSaver`` against PostgreSQL/Neon using psycopg.

    Args:
        settings: Application settings containing ``DATABASE_URL``.
        run_setup: When True, invokes ``await saver.setup()`` to create or
            migrate LangGraph's own checkpoint tables (separate from Alembic
            domain migrations per ADR-6).
    """
    raw_url = get_required_database_url(settings)
    conn_string = normalize_psycopg_url(raw_url)
    async with AsyncPostgresSaver.from_conn_string(conn_string) as saver:
        if run_setup:
            await saver.setup()
        yield saver


@contextmanager
def open_sync_postgres_checkpointer(
    settings: Settings,
    *,
    run_setup: bool = False,
) -> Iterator[PostgresSaver]:
    """Open a sync ``PostgresSaver`` matching ``ApprovalWorkflowStub``'s sync API."""
    raw_url = get_required_database_url(settings)
    conn_string = normalize_psycopg_url(raw_url)
    with PostgresSaver.from_conn_string(conn_string) as saver:
        if run_setup:
            saver.setup()
        yield saver
