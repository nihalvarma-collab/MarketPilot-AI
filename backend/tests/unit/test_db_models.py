"""Offline metadata tests verifying all 15 SQLAlchemy 2.0 ORM models."""

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from marketpilot.db import models as _models  # noqa: F401
from marketpilot.db.base import LANGGRAPH_CHECKPOINT_TABLES, Base

EXPECTED_TABLES = {
    "users",
    "organizations",
    "organization_memberships",
    "workspaces",
    "business_profiles",
    "campaigns",
    "workflow_runs",
    "agent_runs",
    "agent_outputs",
    "content_assets",
    "approvals",
    "analytics_snapshots",
    "integrations",
    "audit_logs",
    "refresh_tokens",
}

TENANT_OWNED_TABLES = {
    "business_profiles",
    "campaigns",
    "workflow_runs",
    "agent_runs",
    "agent_outputs",
    "content_assets",
    "approvals",
    "analytics_snapshots",
    "integrations",
    "audit_logs",
}


def test_all_15_tables_registered_and_no_checkpoint_tables() -> None:
    actual = set(Base.metadata.tables.keys())
    assert actual == EXPECTED_TABLES
    assert actual.isdisjoint(LANGGRAPH_CHECKPOINT_TABLES)


def test_postgres_identifier_lengths_within_63_bytes() -> None:
    too_long: list[tuple[str, str, int]] = []
    for table in Base.metadata.tables.values():
        if len(table.name) > 63:
            too_long.append((table.name, table.name, len(table.name)))
        for constraint in table.constraints:
            if constraint.name and len(constraint.name) > 63:
                too_long.append((table.name, constraint.name, len(constraint.name)))
        for index in table.indexes:
            if index.name and len(index.name) > 63:
                too_long.append((table.name, index.name, len(index.name)))
    assert too_long == []


def test_tenant_tables_have_keys_and_composite_foreign_keys() -> None:
    for table_name in TENANT_OWNED_TABLES:
        table = Base.metadata.tables[table_name]
        assert "organization_id" in table.c
        assert "workspace_id" in table.c
        assert table.c.organization_id.nullable is False
        assert table.c.workspace_id.nullable is False

        composite_fks = [
            fk
            for fk in table.constraints
            if isinstance(fk, ForeignKeyConstraint)
            and fk.column_keys[:2] == ["organization_id", "workspace_id"]
        ]
        assert len(composite_fks) >= 1, f"{table_name} missing composite tenant FK"


def test_uuid_pks_utc_timestamps_jsonb_and_audit_immutability() -> None:
    for table_name, table in Base.metadata.tables.items():
        assert isinstance(table.c.id.type, PG_UUID), f"{table_name}.id must be UUID"
        for col in table.columns:
            if isinstance(col.type, DateTime):
                assert col.type.timezone is True, f"{table_name}.{col.name} must be TIMESTAMPTZ"

    assert isinstance(Base.metadata.tables["business_profiles"].c.brand_voice.type, JSONB)
    assert isinstance(Base.metadata.tables["workflow_runs"].c.task_plan_json.type, JSONB)
    assert isinstance(Base.metadata.tables["agent_outputs"].c.payload_json.type, JSONB)
    assert isinstance(Base.metadata.tables["content_assets"].c.body_json.type, JSONB)
    assert isinstance(Base.metadata.tables["analytics_snapshots"].c.metrics_json.type, JSONB)
    assert isinstance(Base.metadata.tables["audit_logs"].c.metadata_json.type, JSONB)

    # Append-only audit logs carry no updated_at column.
    assert "updated_at" not in Base.metadata.tables["audit_logs"].c


def test_unique_and_check_constraints_exist() -> None:
    def unique_cols(table_name: str) -> set[tuple[str, ...]]:
        table = Base.metadata.tables[table_name]
        uqs = {
            tuple(c.name for c in con.columns)
            for con in table.constraints
            if isinstance(con, UniqueConstraint)
        }
        for col in table.columns:
            if col.unique:
                uqs.add((col.name,))
        return uqs

    assert ("email",) in unique_cols("users")
    assert ("slug",) in unique_cols("organizations")
    assert ("organization_id", "user_id") in unique_cols("organization_memberships")
    assert ("workspace_id",) in unique_cols("business_profiles")
    assert ("workspace_id", "idempotency_key") in unique_cols("workflow_runs")
    assert ("token_hash",) in unique_cols("refresh_tokens")
    assert ("workspace_id", "provider") in unique_cols("integrations")
    assert ("workspace_id", "metric_date", "channel", "content_asset_id") in unique_cols(
        "analytics_snapshots"
    )

    partial_idx_names = {
        idx.name for idx in Base.metadata.tables["analytics_snapshots"].indexes
    }
    assert "uq_analytics_snapshots_campaign_level_null_asset" in partial_idx_names

    wf_idx_names = {idx.name for idx in Base.metadata.tables["workflow_runs"].indexes}
    assert "uq_workflow_runs_ws_checkpoint_thread_id" in wf_idx_names
    assert "checkpoint_thread_id" in Base.metadata.tables["workflow_runs"].c
    assert "error_code" in Base.metadata.tables["workflow_runs"].c
    assert "error_message" in Base.metadata.tables["workflow_runs"].c

    appr_idx_names = {idx.name for idx in Base.metadata.tables["approvals"].indexes}
    assert "uq_approvals_ws_idempotency_key" in appr_idx_names
    assert "checkpoint_thread_id" in Base.metadata.tables["approvals"].c
    assert "idempotency_key" in Base.metadata.tables["approvals"].c

    rt_table = Base.metadata.tables["refresh_tokens"]
    rt_fks = {
        (fk.column_keys[0], fk.elements[0].target_fullname, fk.ondelete)
        for fk in rt_table.constraints
        if isinstance(fk, ForeignKeyConstraint)
    }
    assert ("user_id", "users.id", "CASCADE") in rt_fks
    assert ("replaced_by_id", "refresh_tokens.id", "SET NULL") in rt_fks
    assert "updated_at" not in rt_table.c

    check_count = sum(
        1
        for table in Base.metadata.tables.values()
        for con in table.constraints
        if isinstance(con, CheckConstraint)
    )
    assert check_count >= 16
