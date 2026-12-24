"""Workspace business profile endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import (
    get_db_session,
    require_workspace_permission,
)
from marketpilot.api.schemas.identity import (
    BusinessProfileResponse,
    BusinessProfileUpsertRequest,
)
from marketpilot.core.errors import NotFoundError
from marketpilot.core.logging import get_correlation_id
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.identity import BusinessProfile
from marketpilot.db.repositories import AuditLogRepository, BusinessProfileRepository

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/business-profile", tags=["profiles"])


def _to_profile_response(
    profile: BusinessProfile,
    tenant: TenantContext,
) -> BusinessProfileResponse:
    return BusinessProfileResponse(
        id=str(profile.id),
        organization_id=str(profile.organization_id),
        workspace_id=str(profile.workspace_id),
        brand_name=profile.brand_name,
        industry=profile.industry,
        tagline=profile.tagline,
        brand_voice=list(profile.brand_voice),
        products_services=list(profile.products_services),
        target_markets=list(profile.target_markets),
        prohibited_claims=list(profile.prohibited_claims),
        is_simulated=profile.is_simulated,
        workspace_mode=tenant.workspace_mode.value,
        updated_at=profile.updated_at,
    )


@router.get("", response_model=BusinessProfileResponse)
async def get_business_profile(
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.READ_WORKSPACE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BusinessProfileResponse:
    profile = await BusinessProfileRepository(session, tenant).get_for_workspace()
    if profile is None:
        raise NotFoundError("Business profile not found.", code="BUSINESS_PROFILE_NOT_FOUND")
    return _to_profile_response(profile, tenant)


@router.put("", response_model=BusinessProfileResponse)
async def upsert_business_profile(
    body: BusinessProfileUpsertRequest,
    tenant: Annotated[
        TenantContext,
        Depends(require_workspace_permission(Permission.EDIT_PROFILE)),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BusinessProfileResponse:
    profile = await BusinessProfileRepository(session, tenant).upsert(
        brand_name=body.brand_name,
        industry=body.industry,
        tagline=body.tagline,
        brand_voice=body.brand_voice,
        products_services=body.products_services,
        target_markets=body.target_markets,
        prohibited_claims=body.prohibited_claims,
    )
    await AuditLogRepository(session, tenant).append(
        actor_type="user",
        actor_id=str(tenant.user_id),
        action="business_profile_upserted",
        target_type="business_profile",
        target_id=profile.id,
        correlation_id=get_correlation_id() or "api",
        metadata_json={"brand_name": profile.brand_name, "is_simulated": profile.is_simulated},
    )
    return _to_profile_response(profile, tenant)
