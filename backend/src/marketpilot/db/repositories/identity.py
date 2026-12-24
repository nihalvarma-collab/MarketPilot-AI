"""Async repositories for users, organizations, memberships, workspaces, and brand profiles."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.core.errors import (
    AuthorizationError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    ValidationFailureError,
)
from marketpilot.core.tenant import Permission, Role, TenantContext, WorkspaceMode
from marketpilot.db.models.identity import (
    BusinessProfile,
    Organization,
    OrganizationMembership,
    User,
    Workspace,
)
from marketpilot.db.repositories.base import TenantScopedRepository

_ROLE_RANK: dict[Role, int] = {
    Role.VIEWER: 0,
    Role.MARKETER: 1,
    Role.APPROVER: 2,
    Role.ADMIN: 3,
    Role.OWNER: 4,
}


def _normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not cleaned or "@" not in cleaned:
        raise ValidationFailureError(
            "A valid email address is required.",
            code="INVALID_EMAIL",
            retryable=False,
        )
    return cleaned


def _normalize_slug(slug: str) -> str:
    cleaned = slug.strip().lower()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise ValidationFailureError(
            "Organization slug must be a non-empty string without whitespace.",
            code="INVALID_SLUG",
            retryable=False,
        )
    return cleaned


def _require_tenant(tenant: object) -> TenantContext:
    if not isinstance(tenant, TenantContext):
        raise ConfigurationError(
            "A verified TenantContext is required for tenant-scoped access.",
            code="TENANT_CONTEXT_REQUIRED",
        )
    return tenant


class UserRepository:
    """Identity-level repository for registered user accounts."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        stmt = select(User).where(User.id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        normalized = _normalize_email(email)
        stmt = select(User).where(User.email == normalized)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str,
        is_active: bool = True,
        user_id: UUID | None = None,
    ) -> User:
        normalized = _normalize_email(email)
        if not password_hash or not password_hash.strip():
            raise ValidationFailureError(
                "Password hash is required.",
                code="INVALID_PASSWORD_HASH",
                retryable=False,
            )
        cleaned_name = full_name.strip()
        if not cleaned_name:
            raise ValidationFailureError(
                "Full name is required.",
                code="INVALID_FULL_NAME",
                retryable=False,
            )

        existing = await self.get_by_email(normalized)
        if existing is not None:
            raise ConflictError(
                "An account with this email already exists.",
                code="EMAIL_ALREADY_EXISTS",
            )

        kwargs: dict[str, object] = {
            "email": normalized,
            "password_hash": password_hash,
            "full_name": cleaned_name,
            "is_active": is_active,
        }
        if user_id is not None:
            kwargs["id"] = user_id
        user = User(**kwargs)
        self._session.add(user)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "An account with this email already exists.",
                code="EMAIL_ALREADY_EXISTS",
            ) from exc
        return user


class OrganizationRepository:
    """Repository for tenant organizations with explicit membership/tenant checks."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, organization_id: UUID) -> Organization | None:
        stmt = select(Organization).where(Organization.id == organization_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> Organization | None:
        normalized = _normalize_slug(slug)
        stmt = select(Organization).where(Organization.slug == normalized)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: UUID) -> list[Organization]:
        stmt = (
            select(Organization)
            .join(
                OrganizationMembership,
                OrganizationMembership.organization_id == Organization.id,
            )
            .where(OrganizationMembership.user_id == user_id)
            .order_by(Organization.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        name: str,
        slug: str,
        plan_tier: str = "free",
        organization_id: UUID | None = None,
    ) -> Organization:
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValidationFailureError(
                "Organization name is required.",
                code="INVALID_ORGANIZATION_NAME",
                retryable=False,
            )
        normalized_slug = _normalize_slug(slug)

        existing = await self.get_by_slug(normalized_slug)
        if existing is not None:
            raise ConflictError(
                "An organization with this slug already exists.",
                code="ORGANIZATION_SLUG_EXISTS",
            )

        kwargs: dict[str, object] = {
            "name": cleaned_name,
            "slug": normalized_slug,
            "plan_tier": plan_tier,
            "global_paused": False,
        }
        if organization_id is not None:
            kwargs["id"] = organization_id
        org = Organization(**kwargs)
        self._session.add(org)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "An organization with this slug already exists.",
                code="ORGANIZATION_SLUG_EXISTS",
            ) from exc
        return org

    async def update(
        self,
        *,
        organization_id: UUID,
        tenant: TenantContext,
        name: str | None = None,
        global_paused: bool | None = None,
    ) -> Organization:
        verified = _require_tenant(tenant)
        if verified.organization_id != organization_id:
            raise AuthorizationError(
                "Access denied for organization.",
                code="TENANT_ACCESS_DENIED",
            )
        verified.require_permission(Permission.MANAGE_ORG)
        stmt = select(Organization).where(Organization.id == verified.organization_id)
        result = await self._session.execute(stmt)
        org = result.scalar_one_or_none()
        if org is None:
            raise NotFoundError(
                "Organization not found.",
                code="ORGANIZATION_NOT_FOUND",
            )
        if name is not None:
            cleaned = name.strip()
            if not cleaned:
                raise ValidationFailureError(
                    "Organization name cannot be blank.",
                    code="INVALID_ORGANIZATION_NAME",
                    retryable=False,
                )
            org.name = cleaned
        if global_paused is not None:
            org.global_paused = global_paused
        await self._session.flush()
        return org


class OrganizationMembershipRepository:
    """Repository for org-scoped RBAC memberships."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_for_user_and_org(
        self,
        *,
        user_id: UUID,
        organization_id: UUID,
    ) -> OrganizationMembership | None:
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.organization_id == organization_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_in_org(
        self,
        *,
        membership_id: UUID,
        tenant: TenantContext,
    ) -> OrganizationMembership | None:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.READ_WORKSPACE)
        stmt = select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == verified.organization_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: UUID) -> list[OrganizationMembership]:
        stmt = (
            select(OrganizationMembership)
            .where(OrganizationMembership.user_id == user_id)
            .order_by(OrganizationMembership.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_org(
        self,
        *,
        tenant: TenantContext,
    ) -> list[OrganizationMembership]:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.READ_WORKSPACE)
        stmt = (
            select(OrganizationMembership)
            .where(OrganizationMembership.organization_id == verified.organization_id)
            .order_by(OrganizationMembership.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create_initial_owner(
        self,
        *,
        organization_id: UUID,
        user_id: UUID,
        membership_id: UUID | None = None,
    ) -> OrganizationMembership:
        """Bootstrap owner membership inside the org-creation transaction."""
        kwargs: dict[str, object] = {
            "organization_id": organization_id,
            "user_id": user_id,
            "role": Role.OWNER.value,
        }
        if membership_id is not None:
            kwargs["id"] = membership_id
        membership = OrganizationMembership(**kwargs)
        self._session.add(membership)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "User is already a member of this organization.",
                code="MEMBERSHIP_EXISTS",
            ) from exc
        return membership

    async def add_member(
        self,
        *,
        tenant: TenantContext,
        user_id: UUID,
        role: Role,
    ) -> OrganizationMembership:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.MANAGE_ORG)
        if _ROLE_RANK[role] > _ROLE_RANK[verified.role]:
            raise AuthorizationError(
                "Cannot assign a role higher than the caller's role.",
                code="ROLE_ESCALATION_FORBIDDEN",
            )
        existing = await self.get_for_user_and_org(
            user_id=user_id,
            organization_id=verified.organization_id,
        )
        if existing is not None:
            raise ConflictError(
                "User is already a member of this organization.",
                code="MEMBERSHIP_EXISTS",
            )
        membership = OrganizationMembership(
            organization_id=verified.organization_id,
            user_id=user_id,
            role=role.value,
        )
        self._session.add(membership)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "User is already a member of this organization.",
                code="MEMBERSHIP_EXISTS",
            ) from exc
        return membership

    async def update_role(
        self,
        *,
        tenant: TenantContext,
        membership_id: UUID,
        role: Role,
    ) -> OrganizationMembership:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.MANAGE_ORG)
        if _ROLE_RANK[role] > _ROLE_RANK[verified.role]:
            raise AuthorizationError(
                "Cannot assign a role higher than the caller's role.",
                code="ROLE_ESCALATION_FORBIDDEN",
            )
        membership = await self.get_by_id_in_org(
            membership_id=membership_id,
            tenant=verified,
        )
        if membership is None:
            raise NotFoundError(
                "Organization membership not found.",
                code="MEMBERSHIP_NOT_FOUND",
            )
        membership.role = role.value
        await self._session.flush()
        return membership


class WorkspaceRepository:
    """Repository for org-scoped workspaces enforcing Demo Mode isolation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, workspace_id: UUID) -> Workspace | None:
        """Internal lookup for server-side TenantContext resolution only."""
        stmt = select(Workspace).where(Workspace.id == workspace_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_for_tenant(
        self,
        *,
        workspace_id: UUID,
        tenant: TenantContext,
    ) -> Workspace | None:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.READ_WORKSPACE)
        stmt = select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.organization_id == verified.organization_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_org(self, *, tenant: TenantContext) -> list[Workspace]:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.READ_WORKSPACE)
        stmt = (
            select(Workspace)
            .where(Workspace.organization_id == verified.organization_id)
            .order_by(Workspace.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_user(self, user_id: UUID) -> list[Workspace]:
        stmt = (
            select(Workspace)
            .join(
                OrganizationMembership,
                OrganizationMembership.organization_id == Workspace.organization_id,
            )
            .where(OrganizationMembership.user_id == user_id)
            .order_by(Workspace.created_at.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create_bootstrap(
        self,
        *,
        organization_id: UUID,
        name: str,
        monthly_budget_cap_usd: Decimal = Decimal("0.00"),
        max_agent_steps_per_run: int = 15,
        workspace_id: UUID | None = None,
    ) -> Workspace:
        """Create an initial Demo Mode workspace inside a registration/org transaction."""
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValidationFailureError(
                "Workspace name is required.",
                code="INVALID_WORKSPACE_NAME",
                retryable=False,
            )
        if monthly_budget_cap_usd < Decimal("0"):
            raise ValidationFailureError(
                "Monthly budget cap must be non-negative.",
                code="INVALID_BUDGET_LIMIT",
                retryable=False,
            )
        if not 1 <= max_agent_steps_per_run <= 50:
            raise ValidationFailureError(
                "max_agent_steps_per_run must be between 1 and 50.",
                code="INVALID_STEP_LIMIT",
                retryable=False,
            )
        kwargs: dict[str, object] = {
            "organization_id": organization_id,
            "name": cleaned_name,
            "workspace_mode": WorkspaceMode.DEMO.value,
            "monthly_budget_cap_usd": monthly_budget_cap_usd,
            "max_agent_steps_per_run": max_agent_steps_per_run,
            "kill_switch_active": False,
        }
        if workspace_id is not None:
            kwargs["id"] = workspace_id
        workspace = Workspace(**kwargs)
        self._session.add(workspace)
        await self._session.flush()
        return workspace

    async def create(
        self,
        *,
        tenant: TenantContext,
        name: str,
        workspace_mode: WorkspaceMode = WorkspaceMode.DEMO,
        monthly_budget_cap_usd: Decimal = Decimal("0.00"),
        max_agent_steps_per_run: int = 15,
        workspace_id: UUID | None = None,
    ) -> Workspace:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.MANAGE_ORG)
        if workspace_mode == WorkspaceMode.REAL:
            raise ConfigurationError(
                "Real Business Mode workspaces are not yet enabled (planned for Phase 11).",
                code="REAL_MODE_NOT_ENABLED",
            )
        return await self.create_bootstrap(
            organization_id=verified.organization_id,
            name=name,
            monthly_budget_cap_usd=monthly_budget_cap_usd,
            max_agent_steps_per_run=max_agent_steps_per_run,
            workspace_id=workspace_id,
        )

    async def update_limits(
        self,
        *,
        tenant: TenantContext,
        workspace_id: UUID,
        monthly_budget_cap_usd: Decimal | None = None,
        max_agent_steps_per_run: int | None = None,
    ) -> Workspace:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.MANAGE_LIMITS)
        if workspace_id != verified.workspace_id:
            raise AuthorizationError(
                "Access denied for workspace.",
                code="TENANT_ACCESS_DENIED",
            )
        if monthly_budget_cap_usd is not None and monthly_budget_cap_usd < Decimal("0"):
            raise ValidationFailureError(
                "Monthly budget cap must be non-negative.",
                code="INVALID_BUDGET_LIMIT",
                retryable=False,
            )
        if max_agent_steps_per_run is not None and not 1 <= max_agent_steps_per_run <= 50:
            raise ValidationFailureError(
                "max_agent_steps_per_run must be between 1 and 50.",
                code="INVALID_STEP_LIMIT",
                retryable=False,
            )
        stmt = select(Workspace).where(
            Workspace.id == verified.workspace_id,
            Workspace.organization_id == verified.organization_id,
        )
        result = await self._session.execute(stmt)
        workspace = result.scalar_one_or_none()
        if workspace is None:
            raise NotFoundError("Workspace not found.", code="WORKSPACE_NOT_FOUND")
        if monthly_budget_cap_usd is not None:
            workspace.monthly_budget_cap_usd = monthly_budget_cap_usd
        if max_agent_steps_per_run is not None:
            workspace.max_agent_steps_per_run = max_agent_steps_per_run
        await self._session.flush()
        return workspace

    async def set_kill_switch(
        self,
        *,
        tenant: TenantContext,
        workspace_id: UUID,
        active: bool,
    ) -> Workspace:
        verified = _require_tenant(tenant)
        verified.require_permission(Permission.TOGGLE_KILL_SWITCH)
        if workspace_id != verified.workspace_id:
            raise AuthorizationError(
                "Access denied for workspace.",
                code="TENANT_ACCESS_DENIED",
            )
        stmt = select(Workspace).where(
            Workspace.id == verified.workspace_id,
            Workspace.organization_id == verified.organization_id,
        )
        result = await self._session.execute(stmt)
        workspace = result.scalar_one_or_none()
        if workspace is None:
            raise NotFoundError("Workspace not found.", code="WORKSPACE_NOT_FOUND")
        workspace.kill_switch_active = active
        await self._session.flush()
        return workspace


class BusinessProfileRepository(TenantScopedRepository):
    """Tenant-scoped 1:1 business profile repository for a single workspace."""

    async def get_for_workspace(self) -> BusinessProfile | None:
        self.tenant.require_permission(Permission.READ_WORKSPACE)
        stmt = select(BusinessProfile).where(*self._scope_filters(BusinessProfile))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert(
        self,
        *,
        brand_name: str,
        industry: str,
        tagline: str = "",
        brand_voice: list[str] | tuple[str, ...] = (),
        products_services: list[str] | tuple[str, ...] = (),
        target_markets: list[str] | tuple[str, ...] = (),
        prohibited_claims: list[str] | tuple[str, ...] = (),
    ) -> BusinessProfile:
        self.tenant.require_permission(Permission.EDIT_PROFILE)
        cleaned_brand = brand_name.strip()
        cleaned_industry = industry.strip()
        if not cleaned_brand or not cleaned_industry:
            raise ValidationFailureError(
                "brand_name and industry are required.",
                code="INVALID_BUSINESS_PROFILE",
                retryable=False,
            )

        stmt = select(BusinessProfile).where(*self._scope_filters(BusinessProfile))
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()
        if existing is not None:
            existing.brand_name = cleaned_brand
            existing.industry = cleaned_industry
            existing.tagline = tagline.strip()
            existing.brand_voice = list(brand_voice)
            existing.products_services = list(products_services)
            existing.target_markets = list(target_markets)
            existing.prohibited_claims = list(prohibited_claims)
            if self.tenant.is_demo:
                existing.is_simulated = True
            await self._session.flush()
            return existing

        profile = BusinessProfile(
            **self._tenant_kwargs(),
            brand_name=cleaned_brand,
            industry=cleaned_industry,
            tagline=tagline.strip(),
            brand_voice=list(brand_voice),
            products_services=list(products_services),
            target_markets=list(target_markets),
            prohibited_claims=list(prohibited_claims),
            is_simulated=self.tenant.is_demo,
        )
        self._session.add(profile)
        await self._session.flush()
        return profile
