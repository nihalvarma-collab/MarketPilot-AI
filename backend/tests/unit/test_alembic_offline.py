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
    sql = _run_alembic_sql("downgrade", "20261224_0001:base", "--sql")
    dropped_tables = re.findall(r"DROP TABLE (\w+)", sql)
    assert dropped_tables == list(reversed(EXPECTED_CREATE_ORDER))
