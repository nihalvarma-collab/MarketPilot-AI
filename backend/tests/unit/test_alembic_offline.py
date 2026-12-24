"""Offline Alembic DDL emission tests (no live database or DATABASE_URL required)."""

import re
import subprocess
import sys
from pathlib import Path

from marketpilot.db.base import LANGGRAPH_CHECKPOINT_TABLES

REPO_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "backend" / "alembic.ini"

EXPECTED_CREATE_ORDER = [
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
]


def _run_alembic_sql(*args: str) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ALEMBIC_INI), *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def test_alembic_upgrade_head_sql_offline() -> None:
    sql = _run_alembic_sql("upgrade", "head", "--sql")
    created_tables = re.findall(r"CREATE TABLE (\w+)", sql)
    assert "alembic_version" in created_tables
    domain_tables = [t for t in created_tables if t != "alembic_version"]
    assert domain_tables == EXPECTED_CREATE_ORDER
    assert "JSONB" in sql
    assert "FOREIGN KEY(organization_id, workspace_id" in sql
    assert "uq_analytics_snapshots_campaign_level_null_asset" in sql
    for cp_table in LANGGRAPH_CHECKPOINT_TABLES:
        assert f"CREATE TABLE {cp_table}" not in sql


def test_alembic_downgrade_base_sql_offline() -> None:
    sql = _run_alembic_sql("downgrade", "20261224_0002:base", "--sql")
    dropped_tables = re.findall(r"DROP TABLE (\w+)", sql)
    assert dropped_tables == list(reversed(EXPECTED_CREATE_ORDER))


def test_alembic_upgrade_and_downgrade_0002_sql_offline() -> None:
    upgrade_sql = _run_alembic_sql("upgrade", "20261224_0001:20261224_0002", "--sql")
    created_tables = re.findall(r"CREATE TABLE (\w+)", upgrade_sql)
    assert created_tables == ["refresh_tokens"]
    assert "ck_refresh_tokens_sha256_token_hash" in upgrade_sql
    assert "uq_refresh_tokens_token_hash" in upgrade_sql
    assert "fk_refresh_tokens_user_id_users" in upgrade_sql
    assert "ON DELETE CASCADE" in upgrade_sql
    assert "fk_refresh_tokens_replaced_by_id_refresh_tokens" in upgrade_sql
    assert "ON DELETE SET NULL" in upgrade_sql
    assert "ix_refresh_tokens_user_id" in upgrade_sql
    assert "ix_refresh_tokens_family_id" in upgrade_sql
    assert "ix_refresh_tokens_expires_at" in upgrade_sql
    assert "ALTER TABLE workflow_runs ADD COLUMN checkpoint_thread_id VARCHAR(256)" in upgrade_sql
    assert "ALTER TABLE workflow_runs ADD COLUMN error_code VARCHAR(64)" in upgrade_sql
    assert "ALTER TABLE workflow_runs ADD COLUMN error_message TEXT" in upgrade_sql
    assert "uq_workflow_runs_ws_checkpoint_thread_id" in upgrade_sql
    assert "WHERE checkpoint_thread_id IS NOT NULL" in upgrade_sql
    assert "ALTER TABLE approvals ADD COLUMN checkpoint_thread_id VARCHAR(256)" in upgrade_sql
    assert "ALTER TABLE approvals ADD COLUMN idempotency_key VARCHAR(128)" in upgrade_sql
    assert "uq_approvals_ws_idempotency_key" in upgrade_sql
    assert "WHERE idempotency_key IS NOT NULL" in upgrade_sql
    for cp_table in LANGGRAPH_CHECKPOINT_TABLES:
        assert cp_table not in upgrade_sql

    downgrade_sql = _run_alembic_sql("downgrade", "20261224_0002:20261224_0001", "--sql")
    assert downgrade_sql.index("DROP INDEX uq_approvals_ws_idempotency_key") < downgrade_sql.index(
        "ALTER TABLE approvals DROP COLUMN idempotency_key"
    )
    assert downgrade_sql.index(
        "ALTER TABLE approvals DROP COLUMN checkpoint_thread_id"
    ) < downgrade_sql.index("DROP INDEX uq_workflow_runs_ws_checkpoint_thread_id")
    assert downgrade_sql.index(
        "ALTER TABLE workflow_runs DROP COLUMN checkpoint_thread_id"
    ) < downgrade_sql.index("DROP TABLE refresh_tokens")
    assert re.findall(r"DROP TABLE (\w+)", downgrade_sql) == ["refresh_tokens"]
    for cp_table in LANGGRAPH_CHECKPOINT_TABLES:
        assert cp_table not in downgrade_sql
