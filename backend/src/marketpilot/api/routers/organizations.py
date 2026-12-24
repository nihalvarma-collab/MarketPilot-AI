"""Organization and membership management endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import (
    get_current_user,
    get_db_session,
    get_org_tenant_context,
)
from marketpilot.api.schemas.identity import (
    MemberAddRequest,
    MemberRoleUpdateRequest,
    MembershipResponse,
    OrganizationCreateRequest,
    OrganizationResponse,
    OrganizationUpdateRequest,
)
from marketpilot.core.errors import NotFoundError
from marketpilot.core.tenant import Permission, TenantContext
from marketpilot.db.models.identity import Organization, OrganizationMembership, User
from marketpilot.db.repositories import (
    OrganizationMembershipRepository,
    OrganizationRepository,
    UserRepository,
    WorkspaceRepository,
)

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])


def _to_org_response(org: Organization) -> OrganizationResponse:
    return OrganizationResponse(
        id=str(org.id),
        name=org.name,
        slug=org.slug,
        plan_tier=org.plan_tier,
        global_paused=org.global_paused,
        created_at=org.created_at,
    )


def _to_membership_response(m: OrganizationMembership) -> MembershipResponse:
    return MembershipResponse(
        id=str(m.id),
        organization_id=str(m.organization_id),
        user_id=str(m.user_id),
        role=m.role,
        created_at=m.created_at,
    )


@router.get("", response_model=list[OrganizationResponse])
async def list_organizations(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[OrganizationResponse]:
    orgs = await OrganizationRepository(session).list_for_user(user.id)
    return [_to_org_response(org) for org in orgs]


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    body: OrganizationCreateRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> OrganizationResponse:
    org = await OrganizationRepository(session).create(
        name=body.name,
        slug=body.slug,
        plan_tier="demo",
    )
    await OrganizationMembershipRepository(session).create_initial_owner(
        organization_id=org.id,
        user_id=user.id,
    )
    await WorkspaceRepository(session).create_bootstrap(
        organization_id=org.id,
        name=body.workspace_name,
    )
    return _to_org_response(org)


@router.get("/{org_id}", response_model=OrganizationResponse)
async def get_organization(
    org_id: UUID,
    tenant: Annotated[TenantContext, Depends(get_org_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> OrganizationResponse:
    tenant.require_permission(Permission.READ_WORKSPACE)
    org = await OrganizationRepository(session).get_by_id(org_id)
    if org is None:
        raise NotFoundError("Organization not found.", code="ORGANIZATION_NOT_FOUND")
    return _to_org_response(org)


@router.patch("/{org_id}", response_model=OrganizationResponse)
async def update_organization(
    org_id: UUID,
    body: OrganizationUpdateRequest,
    tenant: Annotated[TenantContext, Depends(get_org_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> OrganizationResponse:
    org = await OrganizationRepository(session).update(
        organization_id=org_id,
        tenant=tenant,
        name=body.name,
        global_paused=body.global_paused,
    )
    return _to_org_response(org)


@router.get("/{org_id}/members", response_model=list[MembershipResponse])
async def list_members(
    tenant: Annotated[TenantContext, Depends(get_org_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[MembershipResponse]:
    members = await OrganizationMembershipRepository(session).list_for_org(tenant=tenant)
    return [_to_membership_response(m) for m in members]


@router.post(
    "/{org_id}/members",
    response_model=MembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_member(
    body: MemberAddRequest,
    tenant: Annotated[TenantContext, Depends(get_org_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MembershipResponse:
    tenant.require_permission(Permission.MANAGE_ORG)
    target_user = await UserRepository(session).get_by_email(str(body.email))
    if target_user is None:
        raise NotFoundError("User account not found.", code="USER_NOT_FOUND")
    membership = await OrganizationMembershipRepository(session).add_member(
        tenant=tenant,
        user_id=target_user.id,
        role=body.role,
    )
    return _to_membership_response(membership)


@router.patch("/{org_id}/members/{membership_id}", response_model=MembershipResponse)
async def update_member_role(
    membership_id: UUID,
    body: MemberRoleUpdateRequest,
    tenant: Annotated[TenantContext, Depends(get_org_tenant_context)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MembershipResponse:
    membership = await OrganizationMembershipRepository(session).update_role(
        tenant=tenant,
        membership_id=membership_id,
        role=body.role,
    )
    return _to_membership_response(membership)
