"""Tenant-scoped repository for campaigns."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from marketpilot.core.errors import NotFoundError, ValidationFailureError
from marketpilot.core.tenant import Permission
from marketpilot.db.models.campaigns import Campaign
from marketpilot.db.repositories.base import TenantScopedRepository

_ALLOWED_CAMPAIGN_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"draft", "active", "paused", "archived"}),
    "active": frozenset({"active", "paused", "completed", "archived"}),
    "paused": frozenset({"paused", "active", "completed", "archived"}),
    "completed": frozenset({"completed", "archived"}),
    "archived": frozenset({"archived"}),
}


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
        if budget_cap_usd < Decimal("0"):
            raise ValidationFailureError(
                "Campaign budget_cap_usd must be non-negative.",
                code="INVALID_BUDGET_LIMIT",
                retryable=False,
            )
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

    async def update(
        self,
        campaign_id: UUID,
        *,
        name: str | None = None,
        objective: str | None = None,
        status: str | None = None,
        budget_cap_usd: Decimal | None = None,
    ) -> Campaign:
        """Update campaign fields strictly inside the caller's workspace."""
        self.tenant.require_permission(Permission.RUN_CAMPAIGNS)
        campaign = await self.get_by_id(campaign_id)
        if campaign is None:
            raise NotFoundError(
                f"Campaign '{campaign_id}' not found in workspace.",
                code="CAMPAIGN_NOT_FOUND",
            )
        if name is not None:
            cleaned_name = name.strip()
            if not cleaned_name:
                raise ValidationFailureError(
                    "Campaign name cannot be blank.",
                    code="INVALID_CAMPAIGN_NAME",
                    retryable=False,
                )
            campaign.name = cleaned_name
        if objective is not None:
            cleaned_objective = objective.strip()
            if not cleaned_objective:
                raise ValidationFailureError(
                    "Campaign objective cannot be blank.",
                    code="INVALID_CAMPAIGN_OBJECTIVE",
                    retryable=False,
                )
            campaign.objective = cleaned_objective
        if budget_cap_usd is not None:
            if budget_cap_usd < Decimal("0"):
                raise ValidationFailureError(
                    "Campaign budget_cap_usd must be non-negative.",
                    code="INVALID_BUDGET_LIMIT",
                    retryable=False,
                )
            campaign.budget_cap_usd = budget_cap_usd
        if status is not None:
            allowed = _ALLOWED_CAMPAIGN_TRANSITIONS.get(campaign.status, frozenset())
            if status not in allowed:
                raise ValidationFailureError(
                    f"Cannot transition campaign from '{campaign.status}' to '{status}'.",
                    code="INVALID_CAMPAIGN_TRANSITION",
                    retryable=False,
                )
            campaign.status = status
        await self._session.flush()
        return campaign

    async def archive(self, campaign_id: UUID) -> Campaign:
        """Archive a campaign within the caller's workspace."""
        return await self.update(campaign_id, status="archived")
