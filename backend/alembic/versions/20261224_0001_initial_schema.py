"""Initial MarketPilot AI schema (14 domain tables).

Revision ID: 20261224_0001
Revises:
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. users
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    # 2. organizations
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("plan_tier", sa.String(length=40), server_default="free", nullable=False),
        sa.Column("global_paused", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
        sa.UniqueConstraint("slug", name=op.f("uq_organizations_slug")),
    )
    op.create_index(op.f("ix_organizations_slug"), "organizations", ["slug"], unique=True)

    # 3. organization_memberships
    op.create_table(
        "organization_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('viewer', 'marketer', 'approver', 'admin', 'owner')",
            name=op.f("ck_organization_memberships_valid_role"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_memberships_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_organization_memberships_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_memberships")),
        sa.UniqueConstraint(
            "organization_id",
            "user_id",
            name=op.f("uq_organization_memberships_organization_id_user_id"),
        ),
    )
    op.create_index(
        op.f("ix_organization_memberships_organization_id"),
        "organization_memberships",
        ["organization_id"],
    )
    op.create_index(
        op.f("ix_organization_memberships_user_id"),
        "organization_memberships",
        ["user_id"],
    )

    # 4. workspaces
    op.create_table(
        "workspaces",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("workspace_mode", sa.String(length=16), nullable=False),
        sa.Column(
            "monthly_budget_cap_usd",
            sa.Numeric(precision=12, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column(
            "max_agent_steps_per_run",
            sa.Integer(),
            server_default="15",
            nullable=False,
        ),
        sa.Column("kill_switch_active", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "workspace_mode IN ('demo', 'real')",
            name=op.f("ck_workspaces_valid_workspace_mode"),
        ),
        sa.CheckConstraint(
            "monthly_budget_cap_usd >= 0",
            name=op.f("ck_workspaces_non_negative_monthly_budget"),
        ),
        sa.CheckConstraint(
            "max_agent_steps_per_run >= 1 AND max_agent_steps_per_run <= 50",
            name=op.f("ck_workspaces_valid_max_agent_steps"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_workspaces_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
        sa.UniqueConstraint("organization_id", "id", name=op.f("uq_workspaces_organization_id_id")),
    )
    op.create_index(op.f("ix_workspaces_organization_id"), "workspaces", ["organization_id"])

    # 5. business_profiles
    op.create_table(
        "business_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_name", sa.String(length=200), nullable=False),
        sa.Column("industry", sa.String(length=200), nullable=False),
        sa.Column("tagline", sa.String(length=200), server_default="", nullable=False),
        sa.Column("brand_voice", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("products_services", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("target_markets", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("prohibited_claims", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name=op.f("fk_business_profiles_organization_id_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_profiles")),
        sa.UniqueConstraint("workspace_id", name=op.f("uq_business_profiles_workspace_id")),
    )
    op.create_index(
        op.f("ix_business_profiles_organization_id"),
        "business_profiles",
        ["organization_id"],
    )
    op.create_index(
        op.f("ix_business_profiles_workspace_id"),
        "business_profiles",
        ["workspace_id"],
    )

    # 6. campaigns
    op.create_table(
        "campaigns",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="draft", nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "budget_cap_usd",
            sa.Numeric(precision=12, scale=2),
            server_default="0.00",
            nullable=False,
        ),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'paused', 'completed', 'archived')",
            name=op.f("ck_campaigns_valid_status"),
        ),
        sa.CheckConstraint(
            "budget_cap_usd >= 0",
            name=op.f("ck_campaigns_non_negative_budget"),
        ),
        sa.CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name=op.f("ck_campaigns_valid_date_range"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_campaigns_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name=op.f("fk_campaigns_organization_id_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_campaigns")),
        sa.UniqueConstraint(
            "organization_id",
            "workspace_id",
            "id",
            name=op.f("uq_campaigns_organization_id_workspace_id_id"),
        ),
    )
    op.create_index(op.f("ix_campaigns_organization_id"), "campaigns", ["organization_id"])
    op.create_index(op.f("ix_campaigns_workspace_id"), "campaigns", ["workspace_id"])
    op.create_index("ix_campaigns_workspace_status", "campaigns", ["workspace_id", "status"])
    op.create_index(
        "ix_campaigns_workspace_created_at",
        "campaigns",
        ["workspace_id", sa.text("created_at DESC")],
    )

    # 7. workflow_runs
    op.create_table(
        "workflow_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("intent_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="queued", nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("task_plan_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("llm_provider", sa.String(length=32), server_default="mock", nullable=False),
        sa.Column(
            "total_cost_usd",
            sa.Numeric(precision=12, scale=6),
            server_default="0.000000",
            nullable=False,
        ),
        sa.Column("correlation_id", sa.String(length=128), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'awaiting_approval', "
            "'completed', 'failed', 'cancelled')",
            name=op.f("ck_workflow_runs_valid_status"),
        ),
        sa.CheckConstraint(
            "total_cost_usd >= 0",
            name=op.f("ck_workflow_runs_non_negative_cost"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.workspace_id", "campaigns.id"],
            name="fk_workflow_runs_tenant_campaign",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_runs")),
        sa.UniqueConstraint(
            "organization_id",
            "workspace_id",
            "id",
            name=op.f("uq_workflow_runs_organization_id_workspace_id_id"),
        ),
        sa.UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name=op.f("uq_workflow_runs_workspace_id_idempotency_key"),
        ),
    )
    op.create_index(
        op.f("ix_workflow_runs_organization_id"),
        "workflow_runs",
        ["organization_id"],
    )
    op.create_index(op.f("ix_workflow_runs_workspace_id"), "workflow_runs", ["workspace_id"])
    op.create_index(op.f("ix_workflow_runs_correlation_id"), "workflow_runs", ["correlation_id"])
    op.create_index(
        "ix_workflow_runs_workspace_status",
        "workflow_runs",
        ["workspace_id", "status"],
    )
    op.create_index(
        "ix_workflow_runs_workspace_created_at",
        "workflow_runs",
        ["workspace_id", sa.text("created_at DESC")],
    )

    # 8. agent_runs
    op.create_table(
        "agent_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_id", sa.String(length=64), nullable=False),
        sa.Column("agent_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('running', 'retrying', 'completed', 'failed', 'cancelled')",
            name=op.f("ck_agent_runs_valid_status"),
        ),
        sa.CheckConstraint("attempt_number >= 1", name=op.f("ck_agent_runs_positive_attempt")),
        sa.CheckConstraint(
            "input_tokens >= 0",
            name=op.f("ck_agent_runs_non_negative_input_tokens"),
        ),
        sa.CheckConstraint(
            "output_tokens >= 0",
            name=op.f("ck_agent_runs_non_negative_output_tokens"),
        ),
        sa.CheckConstraint("latency_ms >= 0", name=op.f("ck_agent_runs_non_negative_latency")),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "workflow_run_id"],
            [
                "workflow_runs.organization_id",
                "workflow_runs.workspace_id",
                "workflow_runs.id",
            ],
            name="fk_agent_runs_tenant_workflow_run",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_runs")),
        sa.UniqueConstraint(
            "organization_id",
            "workspace_id",
            "id",
            name=op.f("uq_agent_runs_organization_id_workspace_id_id"),
        ),
    )
    op.create_index(op.f("ix_agent_runs_organization_id"), "agent_runs", ["organization_id"])
    op.create_index(op.f("ix_agent_runs_workspace_id"), "agent_runs", ["workspace_id"])
    op.create_index(
        "ix_agent_runs_workflow_agent_attempt",
        "agent_runs",
        ["workflow_run_id", "agent_id", "attempt_number"],
    )

    # 9. agent_outputs
    op.create_table(
        "agent_outputs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("schema_version", sa.String(length=32), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("input_artifact_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("risk_flags", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("is_valid", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "agent_run_id"],
            ["agent_runs.organization_id", "agent_runs.workspace_id", "agent_runs.id"],
            name="fk_agent_outputs_tenant_agent_run",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_outputs")),
        sa.UniqueConstraint(
            "organization_id",
            "workspace_id",
            "id",
            name=op.f("uq_agent_outputs_organization_id_workspace_id_id"),
        ),
    )
    op.create_index(op.f("ix_agent_outputs_organization_id"), "agent_outputs", ["organization_id"])
    op.create_index(op.f("ix_agent_outputs_workspace_id"), "agent_outputs", ["workspace_id"])
    op.create_index(
        "ix_agent_outputs_workspace_created_at",
        "agent_outputs",
        ["workspace_id", sa.text("created_at DESC")],
    )

    # 10. content_assets
    op.create_table(
        "content_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_output_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("parent_asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("asset_type", sa.String(length=64), nullable=False),
        sa.Column("channel", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="draft", nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("body_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_content_assets_positive_version")),
        sa.CheckConstraint(
            "char_length(content_hash) = 64",
            name=op.f("ck_content_assets_sha256_content_hash"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', "
            "'simulated_published', 'published', 'archived')",
            name=op.f("ck_content_assets_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.workspace_id", "campaigns.id"],
            name="fk_content_assets_tenant_campaign",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "source_output_id"],
            ["agent_outputs.organization_id", "agent_outputs.workspace_id", "agent_outputs.id"],
            name="fk_content_assets_tenant_source_output",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "parent_asset_id"],
            ["content_assets.organization_id", "content_assets.workspace_id", "content_assets.id"],
            name="fk_content_assets_tenant_parent_asset",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_assets")),
        sa.UniqueConstraint(
            "organization_id",
            "workspace_id",
            "id",
            name=op.f("uq_content_assets_organization_id_workspace_id_id"),
        ),
    )
    op.create_index(
        op.f("ix_content_assets_organization_id"),
        "content_assets",
        ["organization_id"],
    )
    op.create_index(op.f("ix_content_assets_workspace_id"), "content_assets", ["workspace_id"])
    op.create_index(
        "ix_content_assets_workspace_campaign_status",
        "content_assets",
        ["workspace_id", "campaign_id", "status"],
    )
    op.create_index(
        "ix_content_assets_workspace_created_at",
        "content_assets",
        ["workspace_id", sa.text("created_at DESC")],
    )

    # 11. approvals
    op.create_table(
        "approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workflow_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content_asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'superseded')",
            name=op.f("ck_approvals_valid_status"),
        ),
        sa.CheckConstraint(
            "char_length(payload_sha256) = 64",
            name=op.f("ck_approvals_sha256_payload_hash"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by_user_id"],
            ["users.id"],
            name=op.f("fk_approvals_decided_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_approvals_requested_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "workflow_run_id"],
            ["workflow_runs.organization_id", "workflow_runs.workspace_id", "workflow_runs.id"],
            name="fk_approvals_tenant_workflow_run",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "content_asset_id"],
            ["content_assets.organization_id", "content_assets.workspace_id", "content_assets.id"],
            name="fk_approvals_tenant_content_asset",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approvals")),
    )
    op.create_index(op.f("ix_approvals_organization_id"), "approvals", ["organization_id"])
    op.create_index(op.f("ix_approvals_workspace_id"), "approvals", ["workspace_id"])
    op.create_index("ix_approvals_workspace_status", "approvals", ["workspace_id", "status"])
    op.create_index("ix_approvals_workflow_status", "approvals", ["workflow_run_id", "status"])

    # 12. analytics_snapshots
    op.create_table(
        "analytics_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content_asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("channel", sa.String(length=64), nullable=False),
        sa.Column("metric_date", sa.Date(), nullable=False),
        sa.Column("metrics_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.workspace_id", "campaigns.id"],
            name="fk_analytics_snapshots_tenant_campaign",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id", "content_asset_id"],
            ["content_assets.organization_id", "content_assets.workspace_id", "content_assets.id"],
            name="fk_analytics_snapshots_tenant_asset",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_analytics_snapshots")),
        sa.UniqueConstraint(
            "workspace_id",
            "metric_date",
            "channel",
            "content_asset_id",
            name="uq_analytics_snapshots_ws_date_ch_asset",
        ),
    )
    op.create_index(
        op.f("ix_analytics_snapshots_organization_id"),
        "analytics_snapshots",
        ["organization_id"],
    )
    op.create_index(
        op.f("ix_analytics_snapshots_workspace_id"),
        "analytics_snapshots",
        ["workspace_id"],
    )
    op.create_index(
        "ix_analytics_snapshots_workspace_date",
        "analytics_snapshots",
        ["workspace_id", "metric_date"],
    )
    op.create_index(
        "uq_analytics_snapshots_campaign_level_null_asset",
        "analytics_snapshots",
        ["workspace_id", "campaign_id", "metric_date", "channel"],
        unique=True,
        postgresql_where=sa.text("content_asset_id IS NULL"),
    )

    # 13. integrations
    op.create_table(
        "integrations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="disconnected", nullable=False),
        sa.Column("encrypted_credentials_blob", sa.Text(), nullable=True),
        sa.Column("encryption_key_version", sa.String(length=64), nullable=True),
        sa.Column("granted_scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('connected', 'disconnected', 'expired', 'error')",
            name=op.f("ck_integrations_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name=op.f("fk_integrations_organization_id_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_integrations")),
        sa.UniqueConstraint(
            "workspace_id",
            "provider",
            name=op.f("uq_integrations_workspace_id_provider"),
        ),
    )
    op.create_index(op.f("ix_integrations_organization_id"), "integrations", ["organization_id"])
    op.create_index(op.f("ix_integrations_workspace_id"), "integrations", ["workspace_id"])

    # 14. audit_logs (append-only)
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_type", sa.String(length=16), nullable=False),
        sa.Column("actor_id", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("correlation_id", sa.String(length=128), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actor_type IN ('user', 'agent', 'system')",
            name=op.f("ck_audit_logs_valid_actor_type"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name=op.f("fk_audit_logs_organization_id_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(op.f("ix_audit_logs_organization_id"), "audit_logs", ["organization_id"])
    op.create_index(op.f("ix_audit_logs_workspace_id"), "audit_logs", ["workspace_id"])
    op.create_index(op.f("ix_audit_logs_correlation_id"), "audit_logs", ["correlation_id"])
    op.create_index(
        "ix_audit_logs_workspace_created_at",
        "audit_logs",
        ["workspace_id", sa.text("created_at DESC")],
    )
    op.create_index("ix_audit_logs_workspace_action", "audit_logs", ["workspace_id", "action"])


def downgrade() -> None:
    # Exact reverse foreign-key dependency order.
    op.drop_table("audit_logs")
    op.drop_table("integrations")
    op.drop_table("analytics_snapshots")
    op.drop_table("approvals")
    op.drop_table("content_assets")
    op.drop_table("agent_outputs")
    op.drop_table("agent_runs")
    op.drop_table("workflow_runs")
    op.drop_table("campaigns")
    op.drop_table("business_profiles")
    op.drop_table("workspaces")
    op.drop_table("organization_memberships")
    op.drop_table("organizations")
    op.drop_table("users")
