"""Assets, approvals, analytics, integrations, and audit log ORM models (5 of 14 tables)."""

import uuid
from datetime import date, datetime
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
    utcnow,
)


class ContentAsset(UUIDPrimaryKeyMixin, TenantScopedMixin, CreatedAtMixin, Base):
    """Versioned marketing content draft or approved asset."""

    __tablename__ = "content_assets"
    __table_args__ = (
        UniqueConstraint("organization_id", "workspace_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.workspace_id", "campaigns.id"],
            name="fk_content_assets_tenant_campaign",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "source_output_id"],
            ["agent_outputs.organization_id", "agent_outputs.workspace_id", "agent_outputs.id"],
            name="fk_content_assets_tenant_source_output",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "parent_asset_id"],
            ["content_assets.organization_id", "content_assets.workspace_id", "content_assets.id"],
            name="fk_content_assets_tenant_parent_asset",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="positive_version"),
        CheckConstraint("char_length(content_hash) = 64", name="sha256_content_hash"),
        CheckConstraint(
            "status IN ('draft', 'pending_approval', 'approved', 'rejected', "
            "'simulated_published', 'published', 'archived')",
            name="valid_status",
        ),
        Index(
            "ix_content_assets_workspace_campaign_status",
            "workspace_id",
            "campaign_id",
            "status",
        ),
        Index("ix_content_assets_workspace_created_at", "workspace_id", desc("created_at")),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    source_output_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    parent_asset_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    asset_type: Mapped[str] = mapped_column(String(64), nullable=False)
    channel: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="draft", server_default="draft"
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    body_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class Approval(UUIDPrimaryKeyMixin, TenantScopedMixin, CreatedAtMixin, Base):
    """Payload-hash-bound human approval gate record."""

    __tablename__ = "approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "workflow_run_id"],
            ["workflow_runs.organization_id", "workflow_runs.workspace_id", "workflow_runs.id"],
            name="fk_approvals_tenant_workflow_run",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "content_asset_id"],
            ["content_assets.organization_id", "content_assets.workspace_id", "content_assets.id"],
            name="fk_approvals_tenant_content_asset",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'superseded')",
            name="valid_status",
        ),
        CheckConstraint("char_length(payload_sha256) = 64", name="sha256_payload_hash"),
        Index("ix_approvals_workspace_status", "workspace_id", "status"),
        Index("ix_approvals_workflow_status", "workflow_run_id", "status"),
        Index(
            "uq_approvals_ws_idempotency_key",
            "workspace_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    workflow_run_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    content_asset_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    checkpoint_thread_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalyticsSnapshot(UUIDPrimaryKeyMixin, TenantScopedMixin, Base):
    """Daily channel/asset analytics metrics (simulated in Demo Mode)."""

    __tablename__ = "analytics_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "metric_date",
            "channel",
            "content_asset_id",
            name="uq_analytics_snapshots_ws_date_ch_asset",
        ),
        Index(
            "uq_analytics_snapshots_campaign_level_null_asset",
            "workspace_id",
            "campaign_id",
            "metric_date",
            "channel",
            unique=True,
            postgresql_where=text("content_asset_id IS NULL"),
        ),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "campaign_id"],
            ["campaigns.organization_id", "campaigns.workspace_id", "campaigns.id"],
            name="fk_analytics_snapshots_tenant_campaign",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id", "content_asset_id"],
            ["content_assets.organization_id", "content_assets.workspace_id", "content_assets.id"],
            name="fk_analytics_snapshots_tenant_asset",
            ondelete="RESTRICT",
        ),
        Index("ix_analytics_snapshots_workspace_date", "workspace_id", "metric_date"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    content_asset_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    channel: Mapped[str] = mapped_column(String(64), nullable=False)
    metric_date: Mapped[date] = mapped_column(Date, nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )


class Integration(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """External platform integration metadata with encrypted credential blob only."""

    __tablename__ = "integrations"
    __table_args__ = (
        UniqueConstraint("workspace_id", "provider"),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status IN ('connected', 'disconnected', 'expired', 'error')",
            name="valid_status",
        ),
    )

    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="disconnected", server_default="disconnected"
    )
    encrypted_credentials_blob: Mapped[str | None] = mapped_column(Text, nullable=True)
    encryption_key_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    granted_scopes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AuditLog(UUIDPrimaryKeyMixin, TenantScopedMixin, CreatedAtMixin, Base):
    """Append-only immutable governance and security audit log."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "actor_type IN ('user', 'agent', 'system')",
            name="valid_actor_type",
        ),
        Index("ix_audit_logs_workspace_created_at", "workspace_id", desc("created_at")),
        Index("ix_audit_logs_workspace_action", "workspace_id", "action"),
    )

    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
