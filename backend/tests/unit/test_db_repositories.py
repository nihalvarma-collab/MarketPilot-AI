"""Offline tests for tenant-scoped repositories, audit immutability, and BrewNest seed."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from marketpilot.core.errors import (
    ApprovalPayloadMismatchError,
    ApprovalRequiredError,
    AuthorizationError,
    ConfigurationError,
)
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.db.models.assets_governance import Approval, ContentAsset
from marketpilot.db.repositories import (
    ApprovalRepository,
    AuditLogRepository,
    CampaignRepository,
    ContentAssetRepository,
    WorkflowRunRepository,
)
from marketpilot.db.seed import seed_brewnest_demo
from marketpilot.demo import create_demo_tenant_context
from marketpilot.tools import compute_payload_sha256


class _FakeScalarResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value

    def scalars(self) -> "_FakeScalarResult":
        return self

    def all(self) -> list[Any]:
        if self._value is None:
            return []
        if isinstance(self._value, list):
            return self._value
        return [self._value]


class _FakeAsyncSession:
    """Minimal async session double recording statements and added ORM rows."""

    def __init__(self) -> None:
        self.executed_sql: list[str] = []
        self.added: list[Any] = []
        self.store: dict[tuple[type[Any], Any], Any] = {}
        self.next_scalar: Any = None

    def add(self, obj: Any) -> None:
        self.added.append(obj)
        if hasattr(obj, "id") and obj.id is not None:
            self.store[(type(obj), obj.id)] = obj

    async def flush(self) -> None:
        for obj in self.added:
            if hasattr(obj, "id") and obj.id is None:
                obj.id = uuid4()
            if hasattr(obj, "id") and obj.id is not None:
                self.store[(type(obj), obj.id)] = obj

    async def get(self, model: type[Any], key: Any) -> Any:
        return self.store.get((model, key))

    async def execute(self, stmt: Any) -> _FakeScalarResult:
        compiled = str(
            stmt.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )
        self.executed_sql.append(compiled)
        return _FakeScalarResult(self.next_scalar)


def _tenant(role: Role = Role.MARKETER) -> TenantContext:
    return TenantContext(
        user_id=uuid4(),
        organization_id=uuid4(),
        workspace_id=uuid4(),
        role=role,
        workspace_mode=WorkspaceMode.DEMO,
    )


def test_repository_requires_verified_tenant_context() -> None:
    session = _FakeAsyncSession()
    with pytest.raises(ConfigurationError, match="TenantContext is required"):
        CampaignRepository(session, None)  # type: ignore[arg-type]


async def test_all_tenant_queries_filter_by_org_and_workspace() -> None:
    session = _FakeAsyncSession()
    tenant = _tenant(Role.ADMIN)
    target_id = uuid4()

    await CampaignRepository(session, tenant).get_by_id(target_id)
    await CampaignRepository(session, tenant).list_for_workspace(status="draft")
    await WorkflowRunRepository(session, tenant).get_run(target_id)
    await WorkflowRunRepository(session, tenant).list_agent_runs(target_id)
    await ContentAssetRepository(session, tenant).get_by_id(target_id)
    await ContentAssetRepository(session, tenant).list_for_campaign(target_id)
    await ApprovalRepository(session, tenant).list_pending()
    await AuditLogRepository(session, tenant).list_logs(action="run_started")

    assert len(session.executed_sql) == 8
    org_str = str(tenant.organization_id)
    ws_str = str(tenant.workspace_id)
    for sql in session.executed_sql:
        assert "organization_id" in sql and org_str in sql, f"Missing org filter: {sql}"
        assert "workspace_id" in sql and ws_str in sql, f"Missing workspace filter: {sql}"


async def test_audit_log_repository_is_append_and_list_only() -> None:
    for forbidden in ("update", "delete", "remove", "edit", "upsert", "purge"):
        assert not hasattr(AuditLogRepository, forbidden)

    session = _FakeAsyncSession()
    marketer = create_demo_tenant_context(role=Role.MARKETER)
    repo = AuditLogRepository(session, marketer)

    entry = await repo.append(
        actor_type="user",
        actor_id=str(marketer.user_id),
        action="workflow_started",
        target_type="workflow_run",
        correlation_id="corr_audit_1",
        metadata_json={"goal": "demo"},
    )
    assert entry.is_simulated is True
    assert entry.workspace_id == marketer.workspace_id

    with pytest.raises(AuthorizationError):
        await repo.list_logs()


async def test_content_asset_versioning_and_approval_decision_guards() -> None:
    session = _FakeAsyncSession()
    marketer = _tenant(Role.MARKETER)
    approver = _tenant(Role.APPROVER).model_copy(
        update={
            "organization_id": marketer.organization_id,
            "workspace_id": marketer.workspace_id,
        }
    )

    asset_repo = ContentAssetRepository(session, marketer)
    v1 = await asset_repo.create_draft(
        campaign_id=uuid4(),
        asset_type="email_teaser",
        channel="email",
        title="Launch v1",
        body_json={"headline": "Hello BrewNest"},
    )
    session.next_scalar = v1
    v2 = await asset_repo.create_new_version(
        parent_asset_id=v1.id,
        title="Launch v2",
        body_json={"headline": "Hello BrewNest Summer"},
    )
    assert isinstance(v2, ContentAsset)
    assert v2.version == 2
    assert v2.parent_asset_id == v1.id
    assert v2.content_hash != v1.content_hash

    payload_hash = compute_payload_sha256({"headline": "Hello BrewNest"})
    now = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    pending = Approval(
        id=uuid4(),
        organization_id=marketer.organization_id,
        workspace_id=marketer.workspace_id,
        workflow_run_id=uuid4(),
        action_type="email_send",
        status="pending",
        payload_sha256=payload_hash,
        is_simulated=True,
        expires_at=now + timedelta(hours=2),
    )
    session.next_scalar = pending

    # Marketer cannot decide approvals
    with pytest.raises(AuthorizationError):
        await ApprovalRepository(session, marketer).decide(
            approval_id=pending.id,
            decision="approved",
            expected_payload_sha256=payload_hash,
            now=now,
        )

    # Approver rejected on hash mismatch
    with pytest.raises(ApprovalPayloadMismatchError):
        await ApprovalRepository(session, approver).decide(
            approval_id=pending.id,
            decision="approved",
            expected_payload_sha256=compute_payload_sha256({"headline": "TAMPERED"}),
            now=now,
        )

    # Approver succeeds on matching hash
    decided = await ApprovalRepository(session, approver).decide(
        approval_id=pending.id,
        decision="approved",
        expected_payload_sha256=payload_hash,
        notes="Approved for demo.",
        now=now,
    )
    assert decided.status == "approved"
    assert decided.decided_by_user_id == approver.user_id

    # Re-deciding non-pending approval fails cleanly
    with pytest.raises(ApprovalRequiredError, match="already in status"):
        await ApprovalRepository(session, approver).decide(
            approval_id=pending.id,
            decision="rejected",
            expected_payload_sha256=payload_hash,
            now=now,
        )

    # Campaign create records budget and simulated flag
    campaign = await CampaignRepository(session, marketer).create(
        name="Test Campaign",
        objective="Test",
        budget_cap_usd=Decimal("500.00"),
    )
    assert campaign.is_simulated is True


async def test_brewnest_seed_dry_run_and_idempotency() -> None:
    dry = await seed_brewnest_demo(None, dry_run=True)
    assert dry.dry_run is True
    assert len(dry.planned) == 6
    assert dry.integrations_created == 0
    assert all(op.table != "integrations" for op in dry.planned)

    session = _FakeAsyncSession()
    first = await seed_brewnest_demo(session, dry_run=False)
    assert len(first.inserted) == 6
    assert first.skipped_existing == ()
    assert first.integrations_created == 0

    second = await seed_brewnest_demo(session, dry_run=False)
    assert second.inserted == ()
    assert len(second.skipped_existing) == 6
    assert len(session.added) == 6
