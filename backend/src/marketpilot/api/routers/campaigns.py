"""Campaign CRUD endpoints (strictly tenant-scoped, Demo Mode simulated)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import get_db_session, require_workspace_permission
from marketpilot.api.schemas.campaigns import (
    CampaignCreateRequest,
    CampaignResponse,
    CampaignUpdateRequest,
)
from marketpilot.core.errors import NotFoundError
from marketpilot.core.logging import get_correlation_id
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.campaigns import Campaign
from marketpilot.db.repositories import AuditLogRepository, CampaignRepository

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/campaigns", tags=["campaigns"])


def _to_campaign_response(c: Campaign) -> CampaignResponse:
    return CampaignResponse(
        id=str(c.id),
        organization_id=str(c.organization_id),
        workspace_id=str(c.workspace_id),
        name=c.name,
        objective=c.objective,
        status=c.status,
        is_simulated=c.is_simulated,
        budget_cap_usd=str(c.budget_cap_usd),
        created_by=str(c.created_by) if c.created_by else None,
        created_at=c.created_at,
    )


@router.get("", response_model=list[CampaignResponse])
async def list_campaigns(
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[CampaignResponse]:
    campaigns = await CampaignRepository(session, tenant).list_for_workspace(
        status=status_filter,
        limit=limit,
    )
    return [_to_campaign_response(c) for c in campaigns]


@router.post("", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
async def create_campaign(
    body: CampaignCreateRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.RUN_CAMPAIGNS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CampaignResponse:
    campaign = await CampaignRepository(session, tenant).create(
        name=body.name,
        objective=body.objective,
        budget_cap_usd=body.budget_cap_usd,
    )
    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="campaign_created",
        target_type="campaign",
        target_id=campaign.id,
        correlation_id=get_correlation_id() or "api",
        metadata_json={"name": campaign.name, "is_simulated": campaign.is_simulated},
    )
    return _to_campaign_response(campaign)


@router.get("/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(
    campaign_id: UUID,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CampaignResponse:
    campaign = await CampaignRepository(session, tenant).get_by_id(campaign_id)
    if campaign is None:
        raise NotFoundError("Campaign not found in workspace.", code="CAMPAIGN_NOT_FOUND")
    return _to_campaign_response(campaign)


@router.patch("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: UUID,
    body: CampaignUpdateRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.RUN_CAMPAIGNS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CampaignResponse:
    campaign = await CampaignRepository(session, tenant).update(
        campaign_id,
        name=body.name,
        objective=body.objective,
        status=body.status,
        budget_cap_usd=body.budget_cap_usd,
    )
    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="campaign_updated",
        target_type="campaign",
        target_id=campaign.id,
        correlation_id=get_correlation_id() or "api",
        metadata_json={"status": campaign.status},
    )
    return _to_campaign_response(campaign)
