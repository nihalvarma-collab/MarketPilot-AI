"""Campaign and orchestration ORM models (4 of 14 tables)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    desc,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from marketpilot.db.base import (
    Base,
    CreatedAtMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Campaign(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """Marketing campaign owned by a single workspace."""

    __tablename__ = "campaigns"
    __table_args__ = (
        UniqueConstraint("organization_id", "workspace_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('draft', 'active', 'paused', 'completed', 'archived')",
            name="valid_status",
        ),
        CheckConstraint("budget_cap_usd >= 0", name="non_negative_budget"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="valid_date_range",
        ),
        Index("ix_campaigns_workspace_status", "workspace_id", "status"),
        Index("ix_campaigns_workspace_created_at", "workspace_id", desc("created_at")),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default="draft"
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    budget_cap_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class WorkflowRun(UUIDPrimaryKeyMixin, TenantScopedMixin, CreatedAtMixin, Base):
    """Single Master Orchestrator invocation linked to a campaign."""

    __tablename__ = "workflow_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "workspace_id", "id"),
        UniqueConstraint("workspace_id", "idempotency_key"),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.workspace_id", "campaigns.id"],
            name="fk_workflow_runs_tenant_campaign",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'awaiting_approval', "
            "'completed', 'failed', 'cancelled')",
            name="valid_status",
        ),
        CheckConstraint("total_cost_usd >= 0", name="non_negative_cost"),
        Index("ix_workflow_runs_workspace_status", "workspace_id", "status"),
        Index("ix_workflow_runs_workspace_created_at", "workspace_id", desc("created_at")),
        Index(
            "uq_workflow_runs_ws_checkpoint_thread_id",
            "workspace_id",
            "checkpoint_thread_id",
            unique=True,
            postgresql_where=text("checkpoint_thread_id IS NOT NULL"),
        ),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    intent_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", server_default="queued"
    )
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    task_plan_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    llm_provider: Mapped[str] = mapped_column(
        String(32), nullable=False, default="mock", server_default="mock"
    )
    total_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, default=Decimal("0.000000"), server_default="0.000000"
    )
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    checkpoint_thread_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentRun(UUIDPrimaryKeyMixin, TenantScopedMixin, CreatedAtMixin, Base):
    """Single agent execution attempt inside a workflow run."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "workspace_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "workflow_run_id"],
            ["workflow_runs.organization_id", "workflow_runs.workspace_id", "workflow_runs.id"],
            name="fk_agent_runs_tenant_workflow_run",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('running', 'retrying', 'completed', 'failed', 'cancelled')",
            name="valid_status",
        ),
        CheckConstraint("attempt_number >= 1", name="positive_attempt"),
        CheckConstraint("input_tokens >= 0", name="non_negative_input_tokens"),
        CheckConstraint("output_tokens >= 0", name="non_negative_output_tokens"),
        CheckConstraint("latency_ms >= 0", name="non_negative_latency"),
        Index(
            "ix_agent_runs_workflow_agent_attempt",
            "workflow_run_id",
            "agent_id",
            "attempt_number",
        ),
    )

    workflow_run_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentOutput(UUIDPrimaryKeyMixin, TenantScopedMixin, CreatedAtMixin, Base):
    """Immutable validated structured output envelope emitted by an agent run."""

    __tablename__ = "agent_outputs"
    __table_args__ = (
        UniqueConstraint("organization_id", "workspace_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "agent_run_id"],
            ["agent_runs.organization_id", "agent_runs.workspace_id", "agent_runs.id"],
            name="fk_agent_outputs_tenant_agent_run",
            ondelete="CASCADE",
        ),
        Index("ix_agent_outputs_workspace_created_at", "workspace_id", desc("created_at")),
    )

    agent_run_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    input_artifact_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    risk_flags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    is_valid: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
