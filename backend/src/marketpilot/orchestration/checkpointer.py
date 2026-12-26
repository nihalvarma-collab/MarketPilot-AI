"""PostgreSQL checkpointer adapter with strict serialization and tenant guards.

Uses the installed ``langgraph-checkpoint-postgres==3.3.0`` API
(``AsyncPostgresSaver`` / ``PostgresSaver`` with ``psycopg[binary]==3.3.11``).
``run_setup`` defaults to ``False`` so runtime paths never emit DDL.
"""

import asyncio
import re
import selectors
import sys
from collections.abc import AsyncIterator, Coroutine, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from typing import Any
from uuid import UUID

import psycopg
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict

from marketpilot.core.config import Settings
from marketpilot.core.db_guard import resolve_guarded_database_url
from marketpilot.core.errors import (
    AuthorizationError,
    ConfigurationError,
    ValidationFailureError,
)
from marketpilot.core.tenant import TenantContext
from marketpilot.db.session import normalize_psycopg_url

_THREAD_KIND_RE = re.compile(r"[a-z][a-z0-9_]{1,31}")
_THREAD_ENTITY_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
_TENANT_THREAD_ID_RE = re.compile(
    r"mp:org:(?P<org_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
    r":ws:(?P<ws_id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
    r":(?P<kind>[a-z][a-z0-9_]{1,31})"
    r":(?P<entity_id>[A-Za-z0-9_-]{1,128})"
)


class ParsedThreadId(BaseModel):
    """Parsed components of a canonical tenant-scoped LangGraph thread ID."""

    model_config = ConfigDict(frozen=True)

    organization_id: UUID
    workspace_id: UUID
    kind: str
    entity_id: str


def _require_tenant_context(tenant: object) -> TenantContext:
    if not isinstance(tenant, TenantContext):
        raise ConfigurationError(
            "A verified TenantContext is required for checkpoint access.",
            code="TENANT_CONTEXT_REQUIRED",
        )
    return tenant


def build_tenant_thread_id(
    tenant: TenantContext,
    kind: str,
    entity_id: UUID | str,
) -> str:
    """Build a deterministic tenant-scoped thread ID for LangGraph checkpoints.

    Format: ``mp:org:<org_uuid>:ws:<ws_uuid>:<kind>:<entity_id>``.
    Note: The thread ID prefix is a routing/defense-in-depth key only — never
    treat it as standalone authorization.
    """
    verified_tenant = _require_tenant_context(tenant)
    if not isinstance(kind, str) or _THREAD_KIND_RE.fullmatch(kind) is None:
        raise ValidationFailureError(
            "Thread kind must match lowercase identifier format.",
            code="INVALID_THREAD_ID",
            retryable=False,
        )
    entity_str = str(entity_id) if isinstance(entity_id, UUID) else entity_id
    if not isinstance(entity_str, str) or _THREAD_ENTITY_ID_RE.fullmatch(entity_str) is None:
        raise ValidationFailureError(
            "Thread entity_id contains invalid characters or length.",
            code="INVALID_THREAD_ID",
            retryable=False,
        )
    return (
        f"mp:org:{verified_tenant.organization_id}"
        f":ws:{verified_tenant.workspace_id}"
        f":{kind}:{entity_str}"
    )


def parse_tenant_thread_id(thread_id: object) -> ParsedThreadId:
    """Strictly parse a canonical tenant-scoped thread ID, failing closed."""
    if not isinstance(thread_id, str):
        raise ValidationFailureError(
            "Thread ID must be a valid tenant-scoped string.",
            code="INVALID_THREAD_ID",
            retryable=False,
        )
    match = _TENANT_THREAD_ID_RE.fullmatch(thread_id)
    if match is None:
        raise ValidationFailureError(
            "Thread ID is missing, malformed, or non-canonical.",
            code="INVALID_THREAD_ID",
            retryable=False,
        )
    return ParsedThreadId(
        organization_id=UUID(match.group("org_id")),
        workspace_id=UUID(match.group("ws_id")),
        kind=match.group("kind"),
        entity_id=match.group("entity_id"),
    )


def validate_tenant_thread_id(
    thread_id: object,
    tenant: TenantContext,
    *,
    expected_kind: str | None = None,
) -> ParsedThreadId:
    """Verify thread ID format, optional workflow kind, and caller tenant ownership."""
    verified_tenant = _require_tenant_context(tenant)
    parsed = parse_tenant_thread_id(thread_id)
    if expected_kind is not None and parsed.kind != expected_kind:
        raise ValidationFailureError(
            "Thread ID kind does not match this workflow.",
            code="INVALID_THREAD_ID",
            retryable=False,
        )
    if (
        parsed.organization_id != verified_tenant.organization_id
        or parsed.workspace_id != verified_tenant.workspace_id
    ):
        raise AuthorizationError(
            "Thread does not belong to the caller's tenant.",
            code="TENANT_ACCESS_DENIED",
        )
    return parsed


def build_checkpoint_tenant_metadata(
    tenant: TenantContext,
    *,
    kind: str,
) -> dict[str, str]:
    """Build non-secret tenant metadata stamped onto LangGraph checkpoints."""
    verified_tenant = _require_tenant_context(tenant)
    if not isinstance(kind, str) or _THREAD_KIND_RE.fullmatch(kind) is None:
        raise ValidationFailureError(
            "Thread kind must match lowercase identifier format.",
            code="INVALID_THREAD_ID",
            retryable=False,
        )
    return {
        "organization_id": str(verified_tenant.organization_id),
        "workspace_id": str(verified_tenant.workspace_id),
        "workspace_mode": verified_tenant.workspace_mode.value,
        "workflow_kind": kind,
    }


def verify_checkpoint_tenant_context(
    *,
    thread_id: str,
    caller_tenant: TenantContext,
    stored_values: Mapping[str, Any] | None,
    stored_metadata: Mapping[str, Any] | None,
    expected_kind: str | None = None,
) -> None:
    """Fail-closed check verifying stored checkpoint state and metadata match caller tenant.

    Never reveals checkpoint contents or another tenant's identifiers on failure.
    """
    verified_tenant = _require_tenant_context(caller_tenant)
    validate_tenant_thread_id(thread_id, verified_tenant, expected_kind=expected_kind)

    if not isinstance(stored_values, Mapping) or not stored_values:
        raise AuthorizationError(
            "Checkpoint state is missing tenant metadata.",
            code="CHECKPOINT_TENANT_INVALID",
        )

    stored_thread_id = stored_values.get("thread_id")
    if stored_thread_id != thread_id:
        raise AuthorizationError(
            "Checkpoint thread binding is missing or inconsistent.",
            code="CHECKPOINT_TENANT_INVALID",
        )

    stored_tenant = stored_values.get("tenant_context")
    if not isinstance(stored_tenant, TenantContext):
        raise AuthorizationError(
            "Checkpoint tenant context is missing or invalid.",
            code="CHECKPOINT_TENANT_INVALID",
        )
    if (
        stored_tenant.organization_id != verified_tenant.organization_id
        or stored_tenant.workspace_id != verified_tenant.workspace_id
        or stored_tenant.workspace_mode != verified_tenant.workspace_mode
    ):
        raise AuthorizationError(
            "Checkpoint access denied for caller tenant.",
            code="TENANT_ACCESS_DENIED",
        )

    if not isinstance(stored_metadata, Mapping):
        raise AuthorizationError(
            "Checkpoint metadata is missing or invalid.",
            code="CHECKPOINT_TENANT_INVALID",
        )
    expected_org = str(verified_tenant.organization_id)
    expected_ws = str(verified_tenant.workspace_id)
    expected_mode = verified_tenant.workspace_mode.value
    if (
        stored_metadata.get("organization_id") != expected_org
        or stored_metadata.get("workspace_id") != expected_ws
        or stored_metadata.get("workspace_mode") != expected_mode
        or (expected_kind is not None and stored_metadata.get("workflow_kind") != expected_kind)
    ):
        raise AuthorizationError(
            "Checkpoint metadata does not match caller tenant.",
            code="TENANT_ACCESS_DENIED",
        )

# Explicit allowlist of stable, importable MarketPilot types persisted inside
# LangGraph WorkflowState and ApprovalGraphState checkpoints.
# Dynamic generic specializations (e.g. AgentOutput[T]) are intentionally excluded.
CHECKPOINT_ALLOWED_MSGPACK_MODULES: tuple[tuple[str, str], ...] = (
    ("marketpilot.core.tenant", "Role"),
    ("marketpilot.core.tenant", "WorkspaceMode"),
    ("marketpilot.core.tenant", "TenantContext"),
    ("marketpilot.agents.base", "BusinessProfileInput"),
    ("marketpilot.agents.base", "CampaignRequest"),
    ("marketpilot.agents.market_research.schemas", "CompetitorSnapshot"),
    ("marketpilot.agents.market_research.schemas", "MarketResearchReport"),
    ("marketpilot.agents.audience_persona.schemas", "PersonaProfile"),
    ("marketpilot.agents.audience_persona.schemas", "AudiencePersonaReport"),
    ("marketpilot.agents.seo_keyword.schemas", "SeoKeywordCluster"),
    ("marketpilot.agents.seo_keyword.schemas", "SeoKeywordPlan"),
    ("marketpilot.agents.campaign_strategy.schemas", "ChannelAllocation"),
    ("marketpilot.agents.campaign_strategy.schemas", "KpiTarget"),
    ("marketpilot.agents.campaign_strategy.schemas", "CampaignStrategyBrief"),
    ("marketpilot.agents.content_copywriting.schemas", "CopyAsset"),
    ("marketpilot.agents.content_copywriting.schemas", "ContentPackage"),
    ("marketpilot.agents.creative_direction.schemas", "CreativeConcept"),
    ("marketpilot.agents.creative_direction.schemas", "AssetRequirement"),
    ("marketpilot.agents.creative_direction.schemas", "CreativeBriefPackage"),
    ("marketpilot.agents.social_media.schemas", "SocialPostDraft"),
    ("marketpilot.agents.social_media.schemas", "SimulatedSocialPayload"),
    ("marketpilot.agents.social_media.schemas", "SocialMediaPlan"),
    ("marketpilot.agents.email_marketing.schemas", "EmailVariant"),
    ("marketpilot.agents.email_marketing.schemas", "EmailStepDraft"),
    ("marketpilot.agents.email_marketing.schemas", "SimulatedEmailPayload"),
    ("marketpilot.agents.email_marketing.schemas", "EmailSequencePlan"),
    ("marketpilot.agents.brand_safety.schemas", "BrandSafetyReviewFinding"),
    ("marketpilot.agents.brand_safety.schemas", "BrandSafetyReviewReport"),
    ("marketpilot.agents.analytics_optimization.schemas", "SimulatedChannelMetric"),
    ("marketpilot.agents.analytics_optimization.schemas", "KpiPerformanceSummary"),
    ("marketpilot.agents.analytics_optimization.schemas", "ChannelPerformance"),
    ("marketpilot.agents.analytics_optimization.schemas", "OptimizationExperiment"),
    ("marketpilot.agents.analytics_optimization.schemas", "AnalyticsOptimizationReport"),
    ("marketpilot.orchestration.planner", "WorkflowIntent"),
    ("marketpilot.orchestration.state", "WorkflowStatus"),
    ("marketpilot.orchestration.state", "ExecutionStepRecord"),
    ("marketpilot.orchestration.state", "MarketResearchOutput"),
    ("marketpilot.orchestration.state", "AudiencePersonaOutput"),
    ("marketpilot.orchestration.state", "SeoKeywordOutput"),
    ("marketpilot.orchestration.state", "CampaignStrategyOutput"),
    ("marketpilot.orchestration.state", "ContentCopywritingOutput"),
    ("marketpilot.orchestration.state", "CreativeDirectionOutput"),
    ("marketpilot.orchestration.state", "SocialMediaOutput"),
    ("marketpilot.orchestration.state", "EmailMarketingOutput"),
    ("marketpilot.orchestration.state", "BrandSafetyReviewOutput"),
    ("marketpilot.orchestration.state", "AnalyticsOptimizationOutput"),
    ("marketpilot.orchestration.state", "FinalWorkflowOutput"),
    ("marketpilot.tools.policy", "ApprovalRecord"),
    ("marketpilot.tools.simulated_sink", "SimulatedActionRecord"),
)


def build_checkpoint_serde() -> JsonPlusSerializer:
    """Build a strict JsonPlusSerializer allowing only explicit MarketPilot types.

    Disables ``pickle_fallback`` and restricts msgpack deserialization strictly
    to ``CHECKPOINT_ALLOWED_MSGPACK_MODULES`` (plus LangGraph's built-in safe types).
    """
    return JsonPlusSerializer(
        pickle_fallback=False,
        allowed_json_modules=None,
        allowed_msgpack_modules=CHECKPOINT_ALLOWED_MSGPACK_MODULES,
    )


def _create_selector_loop() -> asyncio.AbstractEventLoop:
    return asyncio.SelectorEventLoop(selectors.SelectSelector())


def run_async_with_selector_loop[T](coro: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine inside a scoped SelectorEventLoop on Windows.

    Avoids mutating the global asyncio event-loop policy while satisfying
    psycopg's async event-loop requirement on Windows.
    """
    if sys.platform == "win32":
        return asyncio.run(coro, loop_factory=_create_selector_loop)
    return asyncio.run(coro)


def _ensure_async_psycopg_loop_compatible() -> None:
    if sys.platform != "win32":
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    proactor_cls = getattr(asyncio, "ProactorEventLoop", None)
    if proactor_cls is not None and isinstance(loop, proactor_cls):
        raise ConfigurationError(
            "AsyncPostgresSaver cannot run on Windows ProactorEventLoop. "
            "Use run_async_with_selector_loop() (or a SelectorEventLoop) "
            "or open_sync_postgres_checkpointer().",
            code="UNSUPPORTED_EVENT_LOOP",
        )


def create_in_memory_checkpointer() -> BaseCheckpointSaver[Any]:
    """Return an offline InMemorySaver configured with strict checkpoint serde."""
    return InMemorySaver(serde=build_checkpoint_serde())


@asynccontextmanager
async def open_async_postgres_checkpointer(
    settings: Settings,
    *,
    run_setup: bool = False,
) -> AsyncIterator[AsyncPostgresSaver]:
    """Open an ``AsyncPostgresSaver`` against PostgreSQL/Neon with strict serde.

    Args:
        settings: Application settings containing ``DATABASE_URL``.
        run_setup: When True, invokes ``await saver.setup()`` to create or
            migrate LangGraph's own checkpoint tables (separate from Alembic
            domain migrations per ADR-6). Defaults to ``False``.
    """
    raw_url = resolve_guarded_database_url(settings, target="default")
    conn_string = normalize_psycopg_url(raw_url)
    _ensure_async_psycopg_loop_compatible()
    serde = build_checkpoint_serde()
    async with AsyncPostgresSaver.from_conn_string(conn_string, serde=serde) as saver:
        if run_setup:
            await saver.setup()
        yield saver


@asynccontextmanager
async def open_async_postgres_checkpointer_pool(
    settings: Settings,
    *,
    run_setup: bool = False,
) -> AsyncIterator[AsyncPostgresSaver]:
    """Open a pooled ``AsyncPostgresSaver`` backed by ``psycopg_pool.AsyncConnectionPool``.

    Designed for FastAPI lifespan sharing across concurrent requests. Keeps
    ``run_setup=False`` by default so API startup never executes DDL.
    """
    raw_url = resolve_guarded_database_url(settings, target="default")
    conn_string = normalize_psycopg_url(raw_url)
    _ensure_async_psycopg_loop_compatible()
    serde = build_checkpoint_serde()
    pool = AsyncConnectionPool(
        conninfo=conn_string,
        min_size=settings.checkpoint_pool_min_size,
        max_size=settings.checkpoint_pool_max_size,
        open=False,
        check=AsyncConnectionPool.check_connection,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
    )
    await pool.open(wait=True)
    try:
        saver = AsyncPostgresSaver(pool, serde=serde)
        if run_setup:
            await saver.setup()
        yield saver
    finally:
        await pool.close()


@contextmanager
def open_sync_postgres_checkpointer(
    settings: Settings,
    *,
    run_setup: bool = False,
) -> Iterator[PostgresSaver]:
    """Open a sync ``PostgresSaver`` with strict serde and explicit psycopg options.

    Uses ``psycopg.Connection.connect`` directly because
    ``PostgresSaver.from_conn_string`` does not accept ``serde`` in
    ``langgraph-checkpoint-postgres==3.3.0``.
    """
    raw_url = resolve_guarded_database_url(settings, target="default")
    conn_string = normalize_psycopg_url(raw_url)
    serde = build_checkpoint_serde()
    conn = psycopg.Connection.connect(
        conn_string,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    )
    try:
        saver = PostgresSaver(conn, serde=serde)
        if run_setup:
            saver.setup()
        yield saver
    finally:
        conn.close()
