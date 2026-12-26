"""FastAPI dependencies for DB sessions, auth, CSRF, and server-side TenantContext."""

from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Path, Request
from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.auth.cookies import validate_csrf_origin
from marketpilot.auth.rate_limit import SlidingWindowRateLimiter
from marketpilot.auth.tokens import decode_access_token
from marketpilot.core.config import Settings
from marketpilot.core.errors import AuthenticationError, AuthorizationError, ConfigurationError
from marketpilot.core.tenant import Permission, Role, TenantContext, WorkspaceMode
from marketpilot.db.models.identity import User
from marketpilot.db.repositories import (
    OrganizationMembershipRepository,
    UserRepository,
    WorkspaceRepository,
)
from marketpilot.llm import LLMProvider, LLMProviderManager
from marketpilot.tools.simulated_sink import SimulatedExecutionSink


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    return request.app.state.rate_limiter


def get_llm_provider_manager(request: Request) -> LLMProviderManager:
    manager = getattr(request.app.state, "llm_provider_manager", None)
    if manager is None:
        raise ConfigurationError(
            "LLM provider manager is not initialized.",
            code="LLM_MANAGER_UNAVAILABLE",
        )
    return manager


def get_llm_provider(request: Request) -> LLMProvider:
    manager = getattr(request.app.state, "llm_provider_manager", None)
    if manager is not None:
        return manager.get_active_provider()
    return request.app.state.llm_provider


def get_simulated_sink(request: Request) -> SimulatedExecutionSink:
    return request.app.state.simulated_sink


def get_checkpointer(request: Request) -> BaseCheckpointSaver[Any]:
    saver = getattr(request.app.state, "checkpointer", None)
    if saver is None:
        raise ConfigurationError(
            "Checkpoint store is not initialized.",
            code="CHECKPOINTER_UNAVAILABLE",
        )
    return saver


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a request-scoped AsyncSession that commits on success and rolls back on error."""
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise ConfigurationError(
            "Database session factory is not initialized.",
            code="DATABASE_UNAVAILABLE",
        )
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def require_csrf_origin(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Protect cookie-bearing auth endpoints against cross-site request forgery."""
    validate_csrf_origin(
        origin=request.headers.get("origin"),
        referer=request.headers.get("referer"),
        allowed_origins=settings.cors_allowed_origins,
    )


def _extract_bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    parts = header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthenticationError(
            "Missing or invalid Authorization Bearer header.",
            code="UNAUTHENTICATED",
        )
    return parts[1].strip()


async def get_current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> User:
    """Authenticate caller from signed access JWT and verify active DB user record."""
    token = _extract_bearer_token(request)
    claims = decode_access_token(token, settings=settings)
    user = await UserRepository(session).get_by_id(claims.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError(
            "Authenticated account is inactive or no longer exists.",
            code="UNAUTHENTICATED",
        )
    return user


async def get_org_tenant_context(
    org_id: Annotated[UUID, Path()],
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TenantContext:
    """Resolve verified org-level TenantContext strictly from DB membership."""
    membership = await OrganizationMembershipRepository(session).get_for_user_and_org(
        user_id=user.id,
        organization_id=org_id,
    )
    if membership is None:
        raise AuthorizationError(
            "Access denied for organization.",
            code="TENANT_ACCESS_DENIED",
        )
    return TenantContext(
        user_id=UUID(str(user.id)),
        organization_id=org_id,
        workspace_id=org_id,  # Org-scoped sentinel; never used for workspace table queries.
        role=Role(membership.role),
        workspace_mode=WorkspaceMode.DEMO,
    )


async def get_workspace_tenant_context(
    workspace_id: Annotated[UUID, Path()],
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TenantContext:
    """Resolve verified workspace TenantContext strictly from DB Workspace + Membership."""
    workspace = await WorkspaceRepository(session).get_by_id(workspace_id)
    if workspace is None:
        raise AuthorizationError(
            "Access denied for workspace.",
            code="TENANT_ACCESS_DENIED",
        )
    membership = await OrganizationMembershipRepository(session).get_for_user_and_org(
        user_id=user.id,
        organization_id=workspace.organization_id,
    )
    if membership is None:
        raise AuthorizationError(
            "Access denied for workspace.",
            code="TENANT_ACCESS_DENIED",
        )
    return TenantContext(
        user_id=UUID(str(user.id)),
        organization_id=UUID(str(workspace.organization_id)),
        workspace_id=UUID(str(workspace.id)),
        role=Role(membership.role),
        workspace_mode=WorkspaceMode(workspace.workspace_mode),
    )


def require_workspace_permission(permission: Permission) -> Callable[..., Any]:
    """Dependency factory enforcing RBAC permission on the verified workspace TenantContext."""

    async def _checker(
        tenant: Annotated[TenantContext, Depends(get_workspace_tenant_context)],
    ) -> TenantContext:
        tenant.require_permission(permission)
        return tenant

    return _checker
