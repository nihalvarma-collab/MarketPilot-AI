"""Tenant-scoped repository for campaigns."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from marketpilot.core.tenant import Permission
from marketpilot.db.models.campaigns import Campaign
from marketpilot.db.repositories.base import TenantScopedRepository


class CampaignRepository(TenantScopedRepository):
    """CRUD helpers strictly scoped to the caller's organization and workspace."""

    async def create(
        self,
        *,
        name: str,
        objective: str,
        budget_cap_usd: Decimal,
        campaign_id: UUID | None = None,
    ) -> Campaign:
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        kwargs: dict[str, object] = {
            **self._tenant_kwargs(),
            "name": name,
            "objective": objective,
            "status": "draft",
            "is_simulated": self.tenant.is_demo,
            "budget_cap_usd": budget_cap_usd,
            "created_by": self.tenant.user_id,
        }
        if campaign_id is not None:
            kwargs["id"] = campaign_id
        campaign = Campaign(**kwargs)
        self._session.add(campaign)
        await self._session.flush()
        return campaign

    async def get_by_id(self, campaign_id: UUID) -> Campaign | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(Campaign).where(
            Campaign.id == campaign_id,
            *self._scope_filters(Campaign),
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_workspace(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> list[Campaign]:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(Campaign).where(*self._scope_filters(Campaign))
        if status is not None:
            stmt = stmt.where(Campaign.status == status)
        stmt = stmt.order_by(Campaign.created_at.desc()).limit(max(1, min(limit, 200)))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
