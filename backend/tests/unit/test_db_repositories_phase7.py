"""Offline unit tests for Phase 7 identity, auth, and enhanced tenant repositories."""

import inspect
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from marketpilot.core.errors import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    ValidationFailureError,
)
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.db.models.assets_governance import Approval, ContentAsset
from marketpilot.db.models.auth import RefreshToken
from marketpilot.db.models.campaigns import Campaign, WorkflowRun
from marketpilot.db.models.identity import (
    BusinessProfile,
    OrganizationMembership,
)
from marketpilot.db.repositories import (
    ApprovalRepository,
    BusinessProfileRepository,
    CampaignRepository,
    ContentAssetRepository,
    OrganizationMembershipRepository,
    OrganizationRepository,
    RefreshTokenRepository,
    UserRepository,
    WorkflowRunRepository,
    WorkspaceRepository,
)
from marketpilot.orchestration import build_tenant_thread_id


class _FakeResult:
    def __init__(self, scalar: Any = None, rows: list[Any] | None = None, rowcount: int = 0):
        self._scalar = scalar
        self._rows = rows if rows is not None else ([] if scalar is None else [scalar])
        self.rowcount = rowcount

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalars(self) -> "_FakeResult":
        return self

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeSession:
    def __init__(self) -> None:
        self.executed_sql: list[str] = []
        self.added: list[Any] = []
        self.scalars_queue: list[Any] = []
        self.rowcount: int = 1
        self.raise_on_flush: Exception | None = None

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        if self.raise_on_flush is not None:
            exc = self.raise_on_flush
            self.raise_on_flush = None
            raise exc
        for obj in self.added:
            if hasattr(obj, "id") and obj.id is None:
                obj.id = uuid4()

    async def execute(self, stmt: Any) -> _FakeResult:
        compiled = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )
        self.executed_sql.append(compiled)
        scalar = self.scalars_queue.pop(0) if self.scalars_queue else None
        return _FakeResult(scalar=scalar, rowcount=self.rowcount)


def _tenant(
    role: Role = Role.OWNER,
    *,
    org_id: Any = None,
    ws_id: Any = None,
    mode: WorkspaceMode = WorkspaceMode.DEMO,
) -> TenantContext:
    return TenantContext(
        user_id=uuid4(),
        organization_id=org_id or uuid4(),
        workspace_id=ws_id or uuid4(),
        role=role,
        workspace_mode=mode,
    )


def _hash(ch: str) -> str:
    return ch * 64


async def test_user_repository_normalizes_and_rejects_duplicates() -> None:
    session = _FakeSession()
    repo = UserRepository(session)

    created = await repo.create(
        email="  Alice@Example.COM ",
        password_hash="argon2id$hashed",
        full_name=" Alice Demo ",
    )
    assert created.email == "alice@example.com"
    assert created.full_name == "Alice Demo"

    # Existing duplicate detected before insert
    session.scalars_queue.append(created)
    with pytest.raises(ConflictError) as dup_exc:
        await repo.create(email="alice@example.com", password_hash="hash", full_name="Alice")
    assert dup_exc.value.code == "EMAIL_ALREADY_EXISTS"

    # DB race IntegrityError mapped cleanly to ConflictError
    session.raise_on_flush = IntegrityError("insert", {}, Exception("unique"))
    with pytest.raises(ConflictError) as race_exc:
        await repo.create(email="bob@example.com", password_hash="hash", full_name="Bob")
    assert race_exc.value.code == "EMAIL_ALREADY_EXISTS"

    with pytest.raises(ValidationFailureError):
        await repo.create(email="invalid-email", password_hash="hash", full_name="X")
    with pytest.raises(ValidationFailureError):
        await repo.create(email="ok@example.com", password_hash="  ", full_name="X")


async def test_organization_and_membership_repositories_enforce_scope_and_rbac() -> None:
    session = _FakeSession()
    org_repo = OrganizationRepository(session)
    mem_repo = OrganizationMembershipRepository(session)
    owner = _tenant(Role.OWNER)
    other_owner = _tenant(Role.OWNER)

    org = await org_repo.create(name=" Acme Coffee ", slug=" ACME-Coffee ")
    assert org.slug == "acme-coffee"
    assert org.name == "Acme Coffee"

    session.scalars_queue.append(org)
    with pytest.raises(ConflictError) as slug_exc:
        await org_repo.create(name="Acme 2", slug="acme-coffee")
    assert slug_exc.value.code == "ORGANIZATION_SLUG_EXISTS"

    await org_repo.list_for_user(owner.user_id)
    assert "JOIN organization_memberships" in session.executed_sql[-1]
    assert str(owner.user_id) in session.executed_sql[-1]

    with pytest.raises(AuthorizationError) as cross_exc:
        await org_repo.update(organization_id=owner.organization_id, tenant=other_owner, name="X")
    assert cross_exc.value.code == "TENANT_ACCESS_DENIED"

    session.scalars_queue.append(None)
    with pytest.raises(NotFoundError):
        await org_repo.update(organization_id=owner.organization_id, tenant=owner, name="New")

    # Membership initial owner + org-scoped listing + duplicate check
    init_mem = await mem_repo.create_initial_owner(
        organization_id=owner.organization_id,
        user_id=owner.user_id,
    )
    assert init_mem.role == "owner"

    await mem_repo.list_for_org(tenant=owner)
    assert str(owner.organization_id) in session.executed_sql[-1]

    session.scalars_queue.append(
        OrganizationMembership(
            id=uuid4(),
            organization_id=owner.organization_id,
            user_id=uuid4(),
            role="marketer",
        )
    )
    with pytest.raises(ConflictError) as mem_dup:
        await mem_repo.add_member(tenant=owner, user_id=uuid4(), role=Role.MARKETER)
    assert mem_dup.value.code == "MEMBERSHIP_EXISTS"

    # Non-owner lacks MANAGE_ORG
    with pytest.raises(AuthorizationError):
        await mem_repo.add_member(tenant=_tenant(Role.ADMIN), user_id=uuid4(), role=Role.VIEWER)

    session.scalars_queue.append(None)
    with pytest.raises(NotFoundError):
        await mem_repo.update_role(tenant=owner, membership_id=uuid4(), role=Role.APPROVER)


async def test_workspace_and_business_profile_repositories() -> None:
    session = _FakeSession()
    ws_repo = WorkspaceRepository(session)
    owner = _tenant(Role.OWNER)
    viewer = _tenant(Role.VIEWER, org_id=owner.organization_id, ws_id=owner.workspace_id)

    with pytest.raises(ConfigurationError) as real_exc:
        await ws_repo.create(tenant=owner, name="Live", workspace_mode=WorkspaceMode.REAL)
    assert real_exc.value.code == "REAL_MODE_NOT_ENABLED"

    ws = await ws_repo.create(
        tenant=owner,
        name="Demo WS",
        monthly_budget_cap_usd=Decimal("1000.00"),
    )
    assert ws.organization_id == owner.organization_id
    assert ws.workspace_mode == "demo"

    with pytest.raises(AuthorizationError):
        await ws_repo.update_limits(
            tenant=owner,
            workspace_id=uuid4(),
            monthly_budget_cap_usd=Decimal("500.00"),
        )
    with pytest.raises(ValidationFailureError):
        await ws_repo.update_limits(
            tenant=owner,
            workspace_id=owner.workspace_id,
            monthly_budget_cap_usd=Decimal("-1.00"),
        )
    with pytest.raises(ValidationFailureError):
        await ws_repo.update_limits(
            tenant=owner,
            workspace_id=owner.workspace_id,
            max_agent_steps_per_run=99,
        )

    session.scalars_queue.append(None)
    with pytest.raises(NotFoundError):
        await ws_repo.set_kill_switch(tenant=owner, workspace_id=owner.workspace_id, active=True)

    await ws_repo.get_for_tenant(workspace_id=owner.workspace_id, tenant=owner)
    assert str(owner.organization_id) in session.executed_sql[-1]

    # BusinessProfileRepository
    bp_repo = BusinessProfileRepository(session, owner)
    session.scalars_queue.append(None)
    bp = await bp_repo.upsert(
        brand_name="BrewNest",
        industry="Coffee",
        tagline="Cold brew",
        brand_voice=("warm",),
    )
    assert isinstance(bp, BusinessProfile)
    assert bp.is_simulated is True
    assert bp.workspace_id == owner.workspace_id

    # Update existing stays simulated in Demo Mode
    bp.is_simulated = False
    session.scalars_queue.append(bp)
    updated = await bp_repo.upsert(brand_name="BrewNest Updated", industry="Specialty Coffee")
    assert updated.is_simulated is True
    assert updated.brand_name == "BrewNest Updated"

    with pytest.raises(AuthorizationError):
        await BusinessProfileRepository(session, viewer).upsert(brand_name="X", industry="Y")


async def test_refresh_token_repository_hashes_rotation_and_reuse_revocation() -> None:
    session = _FakeSession()
    repo = RefreshTokenRepository(session)
    user_id = uuid4()
    family_id = uuid4()
    now = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)

    # Raw tokens / non-hex / uppercase rejected
    for bad in ("raw-refresh-token", _hash("A"), "a" * 63, "z" * 64):
        with pytest.raises(ValidationFailureError) as bad_exc:
            await repo.create(
                user_id=user_id,
                family_id=family_id,
                token_hash=bad,
                expires_at=now + timedelta(days=7),
            )
        assert bad_exc.value.code == "INVALID_TOKEN_HASH"

    current = RefreshToken(
        id=uuid4(),
        user_id=user_id,
        family_id=family_id,
        token_hash=_hash("1"),
        expires_at=now + timedelta(days=7),
        revoked_at=None,
    )
    session.scalars_queue.append(current)
    new_tok = await repo.rotate(
        current_token_hash=_hash("1"),
        new_token_hash=_hash("2"),
        new_expires_at=now + timedelta(days=7),
        now=now,
    )
    assert "FOR UPDATE" in session.executed_sql[-1]
    assert current.revoked_at == now
    assert current.replaced_by_id == new_tok.id
    assert new_tok.family_id == family_id
    assert new_tok.user_id == user_id

    # Reuse of already-revoked token revokes entire family
    session.scalars_queue.append(current)
    with pytest.raises(AuthenticationError) as reuse_exc:
        await repo.rotate(
            current_token_hash=_hash("1"),
            new_token_hash=_hash("3"),
            new_expires_at=now + timedelta(days=7),
            now=now + timedelta(minutes=1),
        )
    assert reuse_exc.value.code == "REFRESH_TOKEN_REUSED"
    revoke_sql = session.executed_sql[-1]
    assert "UPDATE refresh_tokens SET revoked_at=" in revoke_sql
    assert str(user_id) in revoke_sql
    assert str(family_id) in revoke_sql

    # Expired token raises REFRESH_TOKEN_EXPIRED and revokes row
    expired = RefreshToken(
        id=uuid4(),
        user_id=user_id,
        family_id=family_id,
        token_hash=_hash("4"),
        expires_at=now - timedelta(seconds=1),
        revoked_at=None,
    )
    session.scalars_queue.append(expired)
    with pytest.raises(AuthenticationError) as exp_exc:
        await repo.rotate(
            current_token_hash=_hash("4"),
            new_token_hash=_hash("5"),
            new_expires_at=now + timedelta(days=7),
            now=now,
        )
    assert exp_exc.value.code == "REFRESH_TOKEN_EXPIRED"
    assert expired.revoked_at == now

    # Missing token returns INVALID_REFRESH_TOKEN
    session.scalars_queue.append(None)
    with pytest.raises(AuthenticationError) as miss_exc:
        await repo.rotate(
            current_token_hash=_hash("9"),
            new_token_hash=_hash("8"),
            new_expires_at=now + timedelta(days=7),
            now=now,
        )
    assert miss_exc.value.code == "INVALID_REFRESH_TOKEN"

    # User-scoped revoke returns False for foreign user / missing
    session.scalars_queue.append(None)
    assert await repo.revoke_by_id_for_user(token_id=uuid4(), user_id=uuid4()) is False
    assert str(session.executed_sql[-1]).count("user_id") >= 1

    await repo.revoke_all_for_user(user_id=user_id, now=now)
    assert "UPDATE refresh_tokens SET revoked_at=" in session.executed_sql[-1]
    assert str(user_id) in session.executed_sql[-1]


async def test_approval_decide_uses_for_update_and_never_accepts_client_role() -> None:
    assert "decider_role" not in inspect.signature(ApprovalRepository.decide).parameters

    session = _FakeSession()
    marketer = _tenant(Role.MARKETER)
    approver = _tenant(
        Role.APPROVER,
        org_id=marketer.organization_id,
        ws_id=marketer.workspace_id,
    )
    repo_m = ApprovalRepository(session, marketer)
    repo_a = ApprovalRepository(session, approver)

    bad_thread = build_tenant_thread_id(_tenant(Role.MARKETER), "approval", "other_01")
    with pytest.raises(AuthorizationError):
        await repo_m.create_request(
            workflow_run_id=uuid4(),
            action_type="social_post",
            payload_sha256=_hash("a"),
            expires_at=datetime.now(tz=UTC) + timedelta(hours=1),
            checkpoint_thread_id=bad_thread,
        )

    valid_thread = build_tenant_thread_id(marketer, "approval", "appr_01")
    existing = Approval(
        id=uuid4(),
        organization_id=marketer.organization_id,
        workspace_id=marketer.workspace_id,
        workflow_run_id=uuid4(),
        action_type="social_post",
        status="pending",
        payload_sha256=_hash("a"),
        expires_at=datetime.now(tz=UTC) + timedelta(hours=1),
    )
    session.scalars_queue.append(existing)
    with pytest.raises(ConflictError) as idem_exc:
        await repo_m.create_request(
            workflow_run_id=uuid4(),
            action_type="social_post",
            payload_sha256=_hash("a"),
            expires_at=datetime.now(tz=UTC) + timedelta(hours=1),
            checkpoint_thread_id=valid_thread,
            idempotency_key="idem_1",
        )
    assert idem_exc.value.code == "APPROVAL_IDEMPOTENCY_CONFLICT"

    session.scalars_queue.append(existing)
    decided = await repo_a.decide(
        approval_id=existing.id,
        decision="approved",
        expected_payload_sha256=_hash("a"),
    )
    assert decided.decided_by_user_id == approver.user_id
    assert "FOR UPDATE" in session.executed_sql[-1]
    assert str(approver.organization_id) in session.executed_sql[-1]
    assert str(approver.workspace_id) in session.executed_sql[-1]

    with pytest.raises(ValidationFailureError):
        await repo_a.decide(
            approval_id=existing.id,
            decision="force",  # type: ignore[arg-type]
            expected_payload_sha256=_hash("a"),
        )


async def test_workflow_campaign_and_asset_phase7_helpers() -> None:
    session = _FakeSession()
    marketer = _tenant(Role.MARKETER)
    approver = _tenant(
        Role.APPROVER,
        org_id=marketer.organization_id,
        ws_id=marketer.workspace_id,
    )
    wf_repo = WorkflowRunRepository(session, marketer)
    wf_thread = build_tenant_thread_id(marketer, "workflow", "run_01")
    foreign_thread = build_tenant_thread_id(_tenant(Role.MARKETER), "workflow", "run_02")

    with pytest.raises(AuthorizationError):
        await wf_repo.create_run(
            campaign_id=uuid4(),
            intent_type="full_campaign",
            correlation_id="c1",
            task_plan_json={},
            checkpoint_thread_id=foreign_thread,
        )

    run = await wf_repo.create_run(
        campaign_id=uuid4(),
        intent_type="full_campaign",
        correlation_id="c1",
        task_plan_json={},
        checkpoint_thread_id=wf_thread,
    )
    assert isinstance(run, WorkflowRun)
    assert run.checkpoint_thread_id == wf_thread

    await wf_repo.list_runs(campaign_id=run.campaign_id, status="queued")
    assert str(marketer.organization_id) in session.executed_sql[-1]
    assert str(marketer.workspace_id) in session.executed_sql[-1]

    await wf_repo.list_agent_outputs(run.id)
    outputs_sql = session.executed_sql[-1]
    assert "JOIN agent_runs" in outputs_sql
    assert outputs_sql.count(str(marketer.organization_id)) >= 2
    assert outputs_sql.count(str(marketer.workspace_id)) >= 2

    other_thread = build_tenant_thread_id(marketer, "workflow", "run_03")
    session.scalars_queue.append(run)
    with pytest.raises(ConflictError) as conflict_exc:
        await wf_repo.set_checkpoint_thread_id(run.id, other_thread)
    assert conflict_exc.value.code == "CHECKPOINT_THREAD_CONFLICT"

    session.scalars_queue.append(run)
    await wf_repo.update_status(run.id, "failed", error_code="ERR", error_message="safe")
    assert run.error_code == "ERR"
    assert run.error_message == "safe"

    with pytest.raises(ValidationFailureError):
        await wf_repo.update_status(run.id, "bogus")

    # Campaign update & archive
    camp_repo = CampaignRepository(session, marketer)
    campaign = Campaign(
        id=uuid4(),
        organization_id=marketer.organization_id,
        workspace_id=marketer.workspace_id,
        name="Old",
        objective="Obj",
        status="draft",
        is_simulated=True,
        budget_cap_usd=Decimal("100.00"),
    )
    session.scalars_queue.append(campaign)
    await camp_repo.update(campaign.id, name=" New ", budget_cap_usd=Decimal("250.00"))
    assert campaign.name == "New"
    assert campaign.budget_cap_usd == Decimal("250.00")

    session.scalars_queue.append(campaign)
    await camp_repo.archive(campaign.id)
    assert campaign.status == "archived"

    session.scalars_queue.append(campaign)
    with pytest.raises(ValidationFailureError):
        await camp_repo.update(campaign.id, status="active")

    # ContentAsset status transitions
    asset = ContentAsset(
        id=uuid4(),
        organization_id=marketer.organization_id,
        workspace_id=marketer.workspace_id,
        campaign_id=campaign.id,
        asset_type="social_ad_copy",
        channel="instagram",
        version=1,
        status="draft",
        title="Post",
        body_json={"headline": "Hi"},
        content_hash=_hash("f"),
        is_simulated=True,
    )
    asset_m = ContentAssetRepository(session, marketer)
    asset_a = ContentAssetRepository(session, approver)

    with pytest.raises(AuthorizationError):
        await asset_m.transition_status(asset.id, new_status="approved")

    with pytest.raises(AuthorizationError) as demo_exc:
        await asset_a.transition_status(asset.id, new_status="published")
    assert demo_exc.value.code == "REAL_PUBLISH_FORBIDDEN_IN_DEMO"

    session.scalars_queue.append(asset)
    with pytest.raises(ValidationFailureError) as skip_exc:
        await asset_a.transition_status(asset.id, new_status="simulated_published")
    assert skip_exc.value.code == "INVALID_ASSET_TRANSITION"

    session.scalars_queue.append(asset)
    await asset_m.transition_status(asset.id, new_status="pending_approval")
    assert asset.status == "pending_approval"

    session.scalars_queue.append(asset)
    await asset_a.transition_status(asset.id, new_status="approved")
    assert asset.status == "approved"

    session.scalars_queue.append(asset)
    await asset_a.transition_status(asset.id, new_status="simulated_published")
    assert asset.status == "simulated_published"
