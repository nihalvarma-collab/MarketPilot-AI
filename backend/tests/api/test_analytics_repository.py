"""Unit tests for AnalyticsSnapshotRepository tenant isolation and Demo Mode invariants."""

from datetime import date
from uuid import uuid4

import pytest

from marketpilot.core.errors import AuthorizationError, ConflictError
from marketpilot.core.tenant import Role, TenantContext, WorkspaceMode
from marketpilot.db.repositories import AnalyticsSnapshotRepository

from ._fake_db import InMemoryDatabase


async def test_analytics_snapshot_repository_tenant_scope_and_conflict() -> None:
    db = InMemoryDatabase()
    org_a = uuid4()
    ws_a = uuid4()
    org_b = uuid4()
    ws_b = uuid4()
    campaign_a = uuid4()

    tenant_a = TenantContext(
        user_id=uuid4(),
        organization_id=org_a,
        workspace_id=ws_a,
        role=Role.MARKETER,
        workspace_mode=WorkspaceMode.DEMO,
    )
    viewer_a = tenant_a.model_copy(update={"role": Role.VIEWER})
    tenant_b = TenantContext(
        user_id=uuid4(),
        organization_id=org_b,
        workspace_id=ws_b,
        role=Role.OWNER,
        workspace_mode=WorkspaceMode.DEMO,
    )

    async with db.session_factory() as session:
        repo = AnalyticsSnapshotRepository(session, tenant_a)
        snap = await repo.record_snapshot(
            campaign_id=campaign_a,
            channel="Instagram",
            metric_date=date(2026, 12, 25),
            metrics_json={"roas": "9.20"},
            source="simulated_demo",
        )
        assert snap.channel == "instagram"
        assert snap.is_simulated is True
        await session.commit()

    # Viewer cannot record snapshots
    async with db.session_factory() as session:
        with pytest.raises(AuthorizationError):
            await AnalyticsSnapshotRepository(session, viewer_a).record_snapshot(
                campaign_id=campaign_a,
                channel="email",
                metric_date=date(2026, 12, 25),
                metrics_json={"roas": "13.44"},
                source="simulated_demo",
            )

    # Tenant B cannot read Tenant A snapshots
    async with db.session_factory() as session:
        foreign_list = await AnalyticsSnapshotRepository(session, tenant_b).list_for_campaign(
            campaign_a
        )
        assert foreign_list == []

    # Tenant A can read its own snapshot
    async with db.session_factory() as session:
        own_list = await AnalyticsSnapshotRepository(session, tenant_a).list_for_campaign(
            campaign_a,
            channel="INSTAGRAM",
        )
        assert len(own_list) == 1
        assert own_list[0].metrics_json["roas"] == "9.20"

    # Simulated IntegrityError translates to ConflictError
    class _BrokenSession:
        def add(self, _obj: object) -> None:
            pass

        async def flush(self) -> None:
            from sqlalchemy.exc import IntegrityError

            raise IntegrityError("dup", {}, Exception("duplicate key"))

    with pytest.raises(ConflictError) as exc_dup:
        await AnalyticsSnapshotRepository(_BrokenSession(), tenant_a).record_snapshot(  # type: ignore[arg-type]
            campaign_id=campaign_a,
            channel="instagram",
            metric_date=date(2026, 12, 25),
            metrics_json={},
            source="simulated_demo",
        )
    assert exc_dup.value.code == "ANALYTICS_SNAPSHOT_CONFLICT"
