"""Identity and tenancy ORM models (5 of 14 tables)."""

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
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


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registered user account."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Top-level tenant organization owning one or more workspaces."""

    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    plan_tier: Mapped[str] = mapped_column(
        String(40), nullable=False, default="free", server_default="free"
    )
    global_paused: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class OrganizationMembership(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Join table assigning a user an RBAC role inside an organization."""

    __tablename__ = "organization_memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id"),
        CheckConstraint(
            "role IN ('viewer', 'marketer', 'approver', 'admin', 'owner')",
            name="valid_role",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)


class Workspace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Isolated workspace (strictly separated into ``demo`` or ``real`` mode)."""

    __tablename__ = "workspaces"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        CheckConstraint("workspace_mode IN ('demo', 'real')", name="valid_workspace_mode"),
        CheckConstraint("monthly_budget_cap_usd >= 0", name="non_negative_monthly_budget"),
        CheckConstraint(
            "max_agent_steps_per_run >= 1 AND max_agent_steps_per_run <= 50",
            name="valid_max_agent_steps",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    workspace_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    monthly_budget_cap_usd: Mapped[float] = mapped_column(
        Numeric(12, 2), nullable=False, default=0, server_default="0.00"
    )
    max_agent_steps_per_run: Mapped[int] = mapped_column(
        Integer, nullable=False, default=15, server_default="15"
    )
    kill_switch_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class BusinessProfile(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    """1:1 brand context injected into agents for a workspace."""

    __tablename__ = "business_profiles"
    __table_args__ = (
        UniqueConstraint("workspace_id"),
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            ondelete="CASCADE",
        ),
    )

    brand_name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str] = mapped_column(String(200), nullable=False)
    tagline: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    brand_voice: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    products_services: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    target_markets: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    prohibited_claims: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
