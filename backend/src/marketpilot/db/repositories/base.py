"""Base class enforcing mandatory TenantContext scoping on every query."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.core.errors import ConfigurationError
from marketpilot.core.tenant import TenantContext


class TenantScopedRepository:
    """Base repository requiring a verified TenantContext for all data access."""

    def __init__(self, session: AsyncSession, tenant: TenantContext) -> None:
        if not isinstance(tenant, TenantContext):
            raise ConfigurationError(
                "A verified TenantContext is required for tenant-scoped repository access.",
                code="TENANT_CONTEXT_REQUIRED",
            )
        self._session = session
        self._tenant = tenant

    @property
    def tenant(self) -> TenantContext:
        return self._tenant

    def _scope_filters(self, model: type[Any]) -> tuple[Any, Any]:
        """Return mandatory organization_id and workspace_id predicates."""
        return (
            model.organization_id == self._tenant.organization_id,
            model.workspace_id == self._tenant.workspace_id,
        )

    def _tenant_kwargs(self) -> dict[str, Any]:
        """Return tenant ownership columns for newly created ORM records."""
        return {
            "organization_id": self._tenant.organization_id,
            "workspace_id": self._tenant.workspace_id,
        }
