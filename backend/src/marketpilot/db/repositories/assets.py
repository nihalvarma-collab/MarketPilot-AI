"""Tenant-scoped repository for versioned content assets."""

from typing import Any
from uuid import UUID

from sqlalchemy import select

from marketpilot.core.errors import (
    AuthorizationError,
    NotFoundError,
    ValidationFailureError,
)
from marketpilot.core.tenant import Permission
from marketpilot.db.models.assets_governance import ContentAsset
from marketpilot.db.repositories.base import TenantScopedRepository
from marketpilot.tools.policy import compute_payload_sha256

_ALLOWED_ASSET_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"draft", "pending_approval", "archived"}),
    "pending_approval": frozenset({"pending_approval", "approved", "rejected", "archived"}),
    "approved": frozenset({"approved", "simulated_published", "published", "archived"}),
    "rejected": frozenset({"rejected", "archived"}),
    "simulated_published": frozenset({"simulated_published", "archived"}),
    "published": frozenset({"published", "archived"}),
    "archived": frozenset({"archived"}),
}
_APPROVER_ONLY_ASSET_STATUSES: frozenset[str] = frozenset(
    {"approved", "rejected", "simulated_published", "published"}
)


class ContentAssetRepository(TenantScopedRepository):
    """Creates immutable-version content assets scoped strictly to a workspace."""

    async def create_draft(
        self,
        *,
        campaign_id: UUID,
        asset_type: str,
        channel: str,
        title: str,
        body_json: dict[str, Any],
        source_output_id: UUID | None = None,
    ) -> ContentAsset:
        self.tenant.require_permission(Permission.EDIT_ASSETS)
        asset = ContentAsset(
            **self._tenant_kwargs(),
            campaign_id=campaign_id,
            source_output_id=source_output_id,
            parent_asset_id=None,
            asset_type=asset_type,
            channel=channel,
            version=1,
            status="draft",
            title=title,
            body_json=body_json,
            content_hash=compute_payload_sha256(body_json),
            is_simulated=self.tenant.is_demo,
        )
        self._session.add(asset)
        await self._session.flush()
        return asset

    async def get_by_id(self, asset_id: UUID) -> ContentAsset | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(ContentAsset).where(
            ContentAsset.id == asset_id,
            *self._scope_filters(ContentAsset),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_new_version(
        self,
        *,
        parent_asset_id: UUID,
        title: str,
        body_json: dict[str, Any],
    ) -> ContentAsset:
        """Create version N+1 linked to parent_asset_id rather than overwriting."""
        self.tenant.require_permission(Permission.EDIT_ASSETS)
        parent = await self.get_by_id(parent_asset_id)
        if parent is None:
            raise NotFoundError(
                f"ContentAsset '{parent_asset_id}' not found in workspace.",
                code="CONTENT_ASSET_NOT_FOUND",
            )
        new_asset = ContentAsset(
            **self._tenant_kwargs(),
            campaign_id=parent.campaign_id,
            source_output_id=parent.source_output_id,
            parent_asset_id=parent.id,
            asset_type=parent.asset_type,
            channel=parent.channel,
            version=parent.version + 1,
            status="draft",
            title=title,
            body_json=body_json,
            content_hash=compute_payload_sha256(body_json),
            is_simulated=self.tenant.is_demo,
        )
        self._session.add(new_asset)
        await self._session.flush()
        return new_asset

    async def list_for_campaign(self, campaign_id: UUID, *, limit: int = 100) -> list[ContentAsset]:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = (
            select(ContentAsset)
            .where(
                ContentAsset.campaign_id == campaign_id,
                *self._scope_filters(ContentAsset),
            )
            .order_by(ContentAsset.created_at.desc())
            .limit(max(1, min(limit, 200)))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def transition_status(
        self,
        asset_id: UUID,
        *,
        new_status: str,
    ) -> ContentAsset:
        """Advance a content asset along valid governance states inside one workspace."""
        if new_status in _APPROVER_ONLY_ASSET_STATUSES:
            self.tenant.require_permission(Permission.APPROVE_ACTIONS)
        else:
            self.tenant.require_permission(Permission.EDIT_ASSETS)

        if self.tenant.is_demo and new_status == "published":
            raise AuthorizationError(
                "Real publish status is forbidden in Demo Mode; use 'simulated_published'.",
                code="REAL_PUBLISH_FORBIDDEN_IN_DEMO",
            )

        asset = await self.get_by_id(asset_id)
        if asset is None:
            raise NotFoundError(
                f"ContentAsset '{asset_id}' not found in workspace.",
                code="CONTENT_ASSET_NOT_FOUND",
            )

        allowed = _ALLOWED_ASSET_TRANSITIONS.get(asset.status, frozenset())
        if new_status not in allowed:
            raise ValidationFailureError(
                f"Cannot transition content asset from '{asset.status}' to '{new_status}'.",
                code="INVALID_ASSET_TRANSITION",
                retryable=False,
            )

        asset.status = new_status
        await self._session.flush()
        return asset
