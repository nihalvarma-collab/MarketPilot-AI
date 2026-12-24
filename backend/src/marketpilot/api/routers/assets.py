"""Content asset retrieval and immutable versioning endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import get_db_session, require_workspace_permission
from marketpilot.api.schemas.campaigns import ContentAssetResponse, ContentAssetVersionRequest
from marketpilot.core.errors import NotFoundError
from marketpilot.core.logging import get_correlation_id
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.assets_governance import ContentAsset
from marketpilot.db.repositories import (
    AuditLogRepository,
    CampaignRepository,
    ContentAssetRepository,
)

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["assets"])


def _to_asset_response(a: ContentAsset) -> ContentAssetResponse:
    return ContentAssetResponse(
        id=str(a.id),
        organization_id=str(a.organization_id),
        workspace_id=str(a.workspace_id),
        campaign_id=str(a.campaign_id),
        source_output_id=str(a.source_output_id) if a.source_output_id else None,
        parent_asset_id=str(a.parent_asset_id) if a.parent_asset_id else None,
        asset_type=a.asset_type,
        channel=a.channel,
        version=a.version,
        status=a.status,
        title=a.title,
        body_json=dict(a.body_json),
        content_hash=a.content_hash,
        is_simulated=a.is_simulated,
        created_at=a.created_at,
    )


@router.get("/campaigns/{campaign_id}/assets", response_model=list[ContentAssetResponse])
async def list_campaign_assets(
    campaign_id: UUID,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[ContentAssetResponse]:
    if await CampaignRepository(session, tenant).get_by_id(campaign_id) is None:
        raise NotFoundError("Campaign not found in workspace.", code="CAMPAIGN_NOT_FOUND")
    assets = await ContentAssetRepository(session, tenant).list_for_campaign(
        campaign_id,
        limit=limit,
    )
    return [_to_asset_response(a) for a in assets]


@router.get("/assets/{asset_id}", response_model=ContentAssetResponse)
async def get_asset(
    asset_id: UUID,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ContentAssetResponse:
    asset = await ContentAssetRepository(session, tenant).get_by_id(asset_id)
    if asset is None:
        raise NotFoundError("Content asset not found in workspace.", code="CONTENT_ASSET_NOT_FOUND")
    return _to_asset_response(asset)


@router.post(
    "/assets/{asset_id}/versions",
    response_model=ContentAssetResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_asset_version(
    asset_id: UUID,
    body: ContentAssetVersionRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.EDIT_ASSETS)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ContentAssetResponse:
    new_asset = await ContentAssetRepository(session, tenant).create_new_version(
        parent_asset_id=asset_id,
        title=body.title,
        body_json=body.body_json,
    )
    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="content_asset_version_created",
        target_type="content_asset",
        target_id=new_asset.id,
        correlation_id=get_correlation_id() or "api",
        metadata_json={"parent_asset_id": str(asset_id), "version": new_asset.version},
    )
    return _to_asset_response(new_asset)
