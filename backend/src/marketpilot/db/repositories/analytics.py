"""Tenant-scoped repository for AnalyticsSnapshot records."""

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from marketpilot.core.errors import ConflictError
from marketpilot.core.tenant import Permission
from marketpilot.db.models.assets_governance import AnalyticsSnapshot
from marketpilot.db.repositories.base import TenantScopedRepository


class AnalyticsSnapshotRepository(TenantScopedRepository):
    """Persists and queries daily channel/asset analytics snapshots per tenant."""

    async def record_snapshot(
        self,
        *,
        campaign_id: UUID,
        channel: str,
        metric_date: date,
        metrics_json: dict[str, Any],
        source: str,
        content_asset_id: UUID | None = None,
    ) -> AnalyticsSnapshot:
        """Persist a single analytics snapshot, forcing is_simulated in Demo Mode."""
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        snapshot = AnalyticsSnapshot(
            **self._tenant_kwargs(),
            campaign_id=campaign_id,
            content_asset_id=content_asset_id,
            channel=channel.strip().lower(),
            metric_date=metric_date,
            metrics_json=dict(metrics_json),
            source=source.strip(),
            is_simulated=self.tenant.is_demo,
        )
        self._session.add(snapshot)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Analytics snapshot already exists for this workspace/date/channel.",
                code="ANALYTICS_SNAPSHOT_CONFLICT",
            ) from exc
        return snapshot

    async def list_for_campaign(
        self,
        campaign_id: UUID,
        *,
        channel: str | None = None,
        limit: int = 100,
    ) -> list[AnalyticsSnapshot]:
        """List tenant-scoped analytics snapshots for a campaign."""
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(AnalyticsSnapshot).where(
            AnalyticsSnapshot.campaign_id == campaign_id,
            *self._scope_filters(AnalyticsSnapshot),
        )
        if channel is not None:
            stmt = stmt.where(AnalyticsSnapshot.channel == channel.strip().lower())
        stmt = stmt.order_by(AnalyticsSnapshot.metric_date.desc()).limit(max(1, min(limit, 200)))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
