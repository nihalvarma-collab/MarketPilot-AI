"""Add refresh_tokens table and checkpoint/idempotency columns on workflow_runs and approvals.

Revision ID: 20261224_0002
Revises: 20261224_0001
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0002"
down_revision: str | None = "20261224_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. refresh_tokens (rotating HttpOnly session token hashes; never raw tokens)
    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(token_hash) = 64",
            name=op.f("ck_refresh_tokens_sha256_token_hash"),
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"],
            ["refresh_tokens.id"],
            name=op.f("fk_refresh_tokens_replaced_by_id_refresh_tokens"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(
        op.f("ix_refresh_tokens_user_id"),
        "refresh_tokens",
        ["user_id"],
    )
    op.create_index(
        op.f("ix_refresh_tokens_family_id"),
        "refresh_tokens",
        ["family_id"],
    )
    op.create_index(
        op.f("ix_refresh_tokens_expires_at"),
        "refresh_tokens",
        ["expires_at"],
    )

    # 2. workflow_runs: link to LangGraph checkpoint thread + safe polling error fields
    op.add_column(
        "workflow_runs",
        sa.Column("checkpoint_thread_id", sa.String(length=256), nullable=True),
    )
    op.add_column(
        "workflow_runs",
        sa.Column("error_code", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "workflow_runs",
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index(
        "uq_workflow_runs_ws_checkpoint_thread_id",
        "workflow_runs",
        ["workspace_id", "checkpoint_thread_id"],
        unique=True,
        postgresql_where=sa.text("checkpoint_thread_id IS NOT NULL"),
    )

    # 3. approvals: link to LangGraph approval thread + idempotency key
    op.add_column(
        "approvals",
        sa.Column("checkpoint_thread_id", sa.String(length=256), nullable=True),
    )
    op.add_column(
        "approvals",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "uq_approvals_ws_idempotency_key",
        "approvals",
        ["workspace_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )


def downgrade() -> None:
    # Exact reverse order: remove only objects introduced by migration 0002.
    op.drop_index("uq_approvals_ws_idempotency_key", table_name="approvals")
    op.drop_column("approvals", "idempotency_key")
    op.drop_column("approvals", "checkpoint_thread_id")

    op.drop_index("uq_workflow_runs_ws_checkpoint_thread_id", table_name="workflow_runs")
    op.drop_column("workflow_runs", "error_message")
    op.drop_column("workflow_runs", "error_code")
    op.drop_column("workflow_runs", "checkpoint_thread_id")

    op.drop_index(op.f("ix_refresh_tokens_expires_at"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_family_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
