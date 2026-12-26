"""FastAPI application factory with guarded lifespan, pools, CORS, and routers."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from marketpilot.api.error_handlers import register_error_handlers
from marketpilot.api.middleware import CorrelationAndSecurityMiddleware
from marketpilot.api.routers import (
    agents,
    approvals,
    assets,
    audit,
    auth,
    campaigns,
    health,
    llm,
    organizations,
    profiles,
    workflows,
    workspaces,
)
from marketpilot.auth.rate_limit import SlidingWindowRateLimiter
from marketpilot.core.config import Settings, get_settings
from marketpilot.core.db_guard import resolve_guarded_database_url
from marketpilot.core.errors import ConfigurationError
from marketpilot.core.logging import configure_logging
from marketpilot.db.session import create_async_engine_from_settings, create_session_factory
from marketpilot.demo import create_brewnest_mock_fixtures, create_brewnest_seo_mock_fixtures
from marketpilot.llm import LLMProvider, LLMProviderManager
from marketpilot.llm.mock_provider import FixtureKey, FixtureValue
from marketpilot.orchestration import open_async_postgres_checkpointer_pool
from marketpilot.tools.simulated_sink import SimulatedExecutionSink


def _merge_default_mock_fixtures() -> dict[FixtureKey, FixtureValue]:
    """Combine Workflow A ($500) and Workflow B ($3,000) fixtures without key collisions."""
    merged: dict[FixtureKey, FixtureValue] = dict(create_brewnest_mock_fixtures())
    for key, value in create_brewnest_seo_mock_fixtures().items():
        if key in merged:
            raise ConfigurationError(
                f"Duplicate mock fixture key detected: {key!r}.",
                code="MOCK_FIXTURE_KEY_COLLISION",
            )
        merged[key] = value
    return merged


def create_app(
    settings: Settings | None = None,
    *,
    enable_db_lifespan: bool = True,
    session_factory_override: async_sessionmaker[AsyncSession] | None = None,
    checkpointer_override: BaseCheckpointSaver[Any] | None = None,
    llm_provider_override: LLMProvider | None = None,
    sink_override: SimulatedExecutionSink | None = None,
    rate_limiter_override: SlidingWindowRateLimiter | None = None,
) -> FastAPI:
    """Construct the FastAPI application with safe Demo Mode defaults and guarded pools."""
    resolved_settings = settings if settings is not None else get_settings()
    configure_logging(level=resolved_settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved_settings
        app.state.rate_limiter = (
            rate_limiter_override
            if rate_limiter_override is not None
            else SlidingWindowRateLimiter()
        )
        app.state.simulated_sink = (
            sink_override if sink_override is not None else SimulatedExecutionSink()
        )
        manager = LLMProviderManager(
            resolved_settings,
            mock_fixtures=_merge_default_mock_fixtures(),
            initial_provider_override=llm_provider_override,
        )
        app.state.llm_provider_manager = manager
        app.state.llm_provider = manager.get_active_provider()
        app.state.engine = None
        app.state.session_factory = session_factory_override
        app.state.checkpointer = checkpointer_override

        async with AsyncExitStack() as stack:
            if (
                enable_db_lifespan
                and session_factory_override is None
                and resolved_settings.database_url is not None
            ):
                # Enforce DEV/TEST/PROD target guard before opening any connection pool.
                resolve_guarded_database_url(resolved_settings, target="default")
                engine = create_async_engine_from_settings(resolved_settings)
                app.state.engine = engine
                app.state.session_factory = create_session_factory(engine)
                stack.push_async_callback(engine.dispose)

                if checkpointer_override is None:
                    # Keep run_setup=False so API startup never executes DDL.
                    saver = await stack.enter_async_context(
                        open_async_postgres_checkpointer_pool(
                            resolved_settings,
                            run_setup=False,
                        )
                    )
                    app.state.checkpointer = saver
            yield

    app = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.cors_allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Correlation-Id"],
    )
    app.add_middleware(CorrelationAndSecurityMiddleware)
    register_error_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(llm.router)
    app.include_router(agents.router)
    app.include_router(organizations.router)
    app.include_router(workspaces.router)
    app.include_router(profiles.router)
    app.include_router(campaigns.router)
    app.include_router(workflows.router)
    app.include_router(assets.router)
    app.include_router(approvals.router)
    app.include_router(audit.router)
    return app
