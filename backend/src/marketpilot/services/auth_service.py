"""Authentication service orchestrating Argon2id, JWT access, and refresh rotation."""

import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.auth.passwords import (
    hash_password,
    password_needs_rehash,
    verify_dummy_password,
    verify_password,
)
from marketpilot.auth.tokens import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
)
from marketpilot.core.config import Settings
from marketpilot.core.errors import AuthenticationError
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.db.models.identity import Organization, User, Workspace
from marketpilot.db.repositories import (
    BusinessProfileRepository,
    OrganizationMembershipRepository,
    OrganizationRepository,
    RefreshTokenRepository,
    UserRepository,
    WorkspaceRepository,
)

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def _build_org_slug(name: str) -> str:
    base = _SLUG_CLEAN_RE.sub("-", name.strip().lower()).strip("-")[:80] or "org"
    return f"{base}-{uuid4().hex[:8]}"


def _refresh_expiry(settings: Settings, now: datetime) -> datetime:
    return now + timedelta(days=settings.refresh_token_expire_days)


async def register_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    full_name: str,
    organization_name: str,
    workspace_name: str,
    settings: Settings,
    now: datetime | None = None,
) -> tuple[User, Organization, Workspace, str, int, str]:
    """Atomically register a user, org, owner membership, demo workspace, and starter profile."""
    current = now if now is not None else datetime.now(tz=UTC)
    password_hash = hash_password(password)

    user_repo = UserRepository(session)
    org_repo = OrganizationRepository(session)
    mem_repo = OrganizationMembershipRepository(session)
    ws_repo = WorkspaceRepository(session)
    rt_repo = RefreshTokenRepository(session)

    user = await user_repo.create(
        email=email,
        password_hash=password_hash,
        full_name=full_name,
    )
    org = await org_repo.create(
        name=organization_name,
        slug=_build_org_slug(organization_name),
        plan_tier="demo",
    )
    await mem_repo.create_initial_owner(
        organization_id=org.id,
        user_id=user.id,
    )
    workspace = await ws_repo.create_bootstrap(
        organization_id=org.id,
        name=workspace_name,
    )
    owner_tenant = TenantContext(
        user_id=UUID(str(user.id)),
        organization_id=UUID(str(org.id)),
        workspace_id=UUID(str(workspace.id)),
        role=Role.OWNER,
        workspace_mode=WorkspaceMode.DEMO,
    )
    await BusinessProfileRepository(session, owner_tenant).upsert(
        brand_name=workspace_name.strip(),
        industry="Marketing (Demo Mode)",
        tagline="Draft workspace profile — simulated Demo Mode.",
    )

    raw_refresh, refresh_hash = generate_refresh_token()
    await rt_repo.create(
        user_id=user.id,
        family_id=uuid4(),
        token_hash=refresh_hash,
        expires_at=_refresh_expiry(settings, current),
    )
    access_token, expires_in = create_access_token(
        user_id=user.id,
        settings=settings,
        now=current,
    )
    return user, org, workspace, access_token, expires_in, raw_refresh


async def login_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    settings: Settings,
    now: datetime | None = None,
) -> tuple[User, str, int, str]:
    """Authenticate a user with Argon2id and issue JWT access + rotating refresh token."""
    current = now if now is not None else datetime.now(tz=UTC)
    user_repo = UserRepository(session)
    rt_repo = RefreshTokenRepository(session)

    user = await user_repo.get_by_email(email)
    if user is None or not user.is_active:
        verify_dummy_password(password)
        raise AuthenticationError(
            "Invalid email or password.",
            code="INVALID_CREDENTIALS",
        )

    if not verify_password(password, user.password_hash):
        raise AuthenticationError(
            "Invalid email or password.",
            code="INVALID_CREDENTIALS",
        )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        await session.flush()

    raw_refresh, refresh_hash = generate_refresh_token()
    await rt_repo.create(
        user_id=user.id,
        family_id=uuid4(),
        token_hash=refresh_hash,
        expires_at=_refresh_expiry(settings, current),
    )
    access_token, expires_in = create_access_token(
        user_id=user.id,
        settings=settings,
        now=current,
    )
    return user, access_token, expires_in, raw_refresh


async def refresh_session(
    session: AsyncSession,
    *,
    raw_refresh_token: str | None,
    settings: Settings,
    now: datetime | None = None,
) -> tuple[str, int, str]:
    """Rotate a refresh token; commits family-wide revocation on reuse before raising 401."""
    if not raw_refresh_token:
        raise AuthenticationError(
            "Refresh token cookie is missing.",
            code="INVALID_REFRESH_TOKEN",
        )
    current = now if now is not None else datetime.now(tz=UTC)
    current_hash = hash_refresh_token(raw_refresh_token)
    new_raw, new_hash = generate_refresh_token()

    rt_repo = RefreshTokenRepository(session)
    try:
        rotated = await rt_repo.rotate(
            current_token_hash=current_hash,
            new_token_hash=new_hash,
            new_expires_at=_refresh_expiry(settings, current),
            now=current,
        )
    except AuthenticationError as exc:
        if exc.code in {"REFRESH_TOKEN_REUSED", "REFRESH_TOKEN_EXPIRED"}:
            await session.commit()
        raise

    user = await UserRepository(session).get_by_id(rotated.user_id)
    if user is None or not user.is_active:
        await rt_repo.revoke_family(
            user_id=rotated.user_id,
            family_id=rotated.family_id,
            now=current,
        )
        await session.commit()
        raise AuthenticationError(
            "Account is inactive or unavailable.",
            code="INVALID_CREDENTIALS",
        )

    access_token, expires_in = create_access_token(
        user_id=user.id,
        settings=settings,
        now=current,
    )
    return access_token, expires_in, new_raw


async def logout_session(
    session: AsyncSession,
    *,
    raw_refresh_token: str | None,
    now: datetime | None = None,
) -> None:
    """Revoke the refresh token's session family on logout (idempotent)."""
    if not raw_refresh_token:
        return
    current = now if now is not None else datetime.now(tz=UTC)
    token_hash = hash_refresh_token(raw_refresh_token)
    rt_repo = RefreshTokenRepository(session)
    record = await rt_repo.get_by_token_hash(token_hash=token_hash, for_update=True)
    if record is not None:
        await rt_repo.revoke_family(
            user_id=record.user_id,
            family_id=record.family_id,
            now=current,
        )


async def list_user_memberships(
    session: AsyncSession,
    user_id: UUID,
) -> list[dict[str, object]]:
    """Return safe org and workspace summaries for the authenticated user."""
    orgs = await OrganizationRepository(session).list_for_user(user_id)
    memberships = await OrganizationMembershipRepository(session).list_for_user(user_id)
    workspaces = await WorkspaceRepository(session).list_for_user(user_id)

    role_by_org = {m.organization_id: m.role for m in memberships}
    ws_by_org: dict[UUID, list[dict[str, object]]] = {}
    for ws in workspaces:
        ws_by_org.setdefault(ws.organization_id, []).append(
            {
                "id": str(ws.id),
                "name": ws.name,
                "workspace_mode": ws.workspace_mode,
                "kill_switch_active": ws.kill_switch_active,
            }
        )

    return [
        {
            "organization_id": str(org.id),
            "name": org.name,
            "slug": org.slug,
            "role": role_by_org.get(org.id, "viewer"),
            "workspaces": ws_by_org.get(org.id, []),
        }
        for org in orgs
    ]
