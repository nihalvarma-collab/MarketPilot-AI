"""Idempotent Demo Mode seed script for fictional BrewNest Coffee data.

Creates ONLY Demo Mode records (never creates integrations, API credentials,
or external actions). Supports ``--dry-run`` without requiring DATABASE_URL.
"""

import argparse
import asyncio
import json
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.core.config import get_settings
from marketpilot.db.models.campaigns import Campaign
from marketpilot.db.models.identity import (
    BusinessProfile,
    Organization,
    OrganizationMembership,
    User,
    Workspace,
)
from marketpilot.db.session import (
    create_async_engine_from_settings,
    create_session_factory,
    session_scope,
)
from marketpilot.demo import (
    create_demo_tenant_context,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)

# Deterministic seed UUIDs guarantee idempotency across repeated runs.
DEMO_PROFILE_ID = UUID("00000000-0000-0000-0000-000000001000")
DEMO_MEMBERSHIP_ID = UUID("00000000-0000-0000-0000-000000000011")
DEMO_CAMPAIGN_ID = UUID("00000000-0000-0000-0000-000000002000")


class SeedOperation(BaseModel):
    """Describes one idempotent upsert entry in the BrewNest seed plan."""

    model_config = ConfigDict(frozen=True)

    table: str
    record_id: str
    summary: str
    is_simulated: bool = True


class SeedResult(BaseModel):
    """Summary returned by dry-run or live seed execution."""

    model_config = ConfigDict(frozen=True)

    dry_run: bool
    inserted: tuple[str, ...] = ()
    skipped_existing: tuple[str, ...] = ()
    planned: tuple[SeedOperation, ...] = ()
    integrations_created: int = 0


def build_brewnest_seed_objects() -> list[tuple[type[Any], UUID, dict[str, Any], str]]:
    """Build deterministic ORM seed payloads for the fictional BrewNest demo workspace."""
    tenant = create_demo_tenant_context()
    profile = get_brewnest_profile()
    campaign_req = get_default_brewnest_campaign_request()

    return [
        (
            User,
            tenant.user_id,
            {
                "id": tenant.user_id,
                "email": "demo@brewnest.example",
                # Non-login placeholder hash: Demo fixture cannot authenticate as a real account.
                "password_hash": "!DEMO_ACCOUNT_NO_PASSWORD_LOGIN!",
                "full_name": "BrewNest Demo Marketer",
                "is_active": True,
            },
            "Fictional BrewNest Demo user",
        ),
        (
            Organization,
            tenant.organization_id,
            {
                "id": tenant.organization_id,
                "name": "BrewNest Coffee Demo Org",
                "slug": "brewnest-coffee-demo",
                "plan_tier": "demo",
                "global_paused": False,
            },
            "Demo organization for BrewNest Coffee",
        ),
        (
            OrganizationMembership,
            DEMO_MEMBERSHIP_ID,
            {
                "id": DEMO_MEMBERSHIP_ID,
                "organization_id": tenant.organization_id,
                "user_id": tenant.user_id,
                "role": tenant.role.value,
            },
            "Marketer role membership for Demo user",
        ),
        (
            Workspace,
            tenant.workspace_id,
            {
                "id": tenant.workspace_id,
                "organization_id": tenant.organization_id,
                "name": "BrewNest Demo Workspace",
                "workspace_mode": "demo",
                "monthly_budget_cap_usd": Decimal("5000.00"),
                "max_agent_steps_per_run": 15,
                "kill_switch_active": False,
            },
            "Isolated Demo Mode workspace (zero real integrations)",
        ),
        (
            BusinessProfile,
            DEMO_PROFILE_ID,
            {
                "id": DEMO_PROFILE_ID,
                "organization_id": tenant.organization_id,
                "workspace_id": tenant.workspace_id,
                "brand_name": profile.brand_name,
                "industry": profile.industry,
                "tagline": profile.tagline,
                "brand_voice": list(profile.brand_voice),
                "products_services": list(profile.products_services),
                "target_markets": list(profile.target_markets),
                "prohibited_claims": list(profile.prohibited_claims),
                "is_simulated": True,
            },
            "BrewNest Coffee fictional brand profile",
        ),
        (
            Campaign,
            DEMO_CAMPAIGN_ID,
            {
                "id": DEMO_CAMPAIGN_ID,
                "organization_id": tenant.organization_id,
                "workspace_id": tenant.workspace_id,
                "name": "BrewNest Summer Cold Brew Reset (Simulated)",
                "objective": campaign_req.campaign_goal,
                "status": "draft",
                "is_simulated": True,
                "budget_cap_usd": campaign_req.budget_usd,
                "created_by": tenant.user_id,
            },
            "Default simulated BrewNest summer launch campaign",
        ),
    ]


async def seed_brewnest_demo(
    session: AsyncSession | None,
    *,
    dry_run: bool = False,
) -> SeedResult:
    """Seed fictional BrewNest Coffee records idempotently (or return dry-run plan)."""
    entries = build_brewnest_seed_objects()
    planned = tuple(
        SeedOperation(
            table=model.__tablename__,
            record_id=str(record_id),
            summary=summary,
        )
        for model, record_id, _values, summary in entries
    )

    if dry_run:
        return SeedResult(dry_run=True, planned=planned, integrations_created=0)

    if session is None:
        raise ValueError("An AsyncSession is required when dry_run=False.")

    inserted: list[str] = []
    skipped: list[str] = []
    for model, record_id, values, _summary in entries:
        existing = await session.get(model, record_id)
        key_label = f"{model.__tablename__}:{record_id}"
        if existing is not None:
            skipped.append(key_label)
            continue
        session.add(model(**values))
        await session.flush()
        inserted.append(key_label)

    return SeedResult(
        dry_run=False,
        inserted=tuple(inserted),
        skipped_existing=tuple(skipped),
        planned=planned,
        integrations_created=0,
    )


async def _run_cli(*, dry_run: bool) -> SeedResult:
    if dry_run:
        return await seed_brewnest_demo(None, dry_run=True)

    settings = get_settings()
    engine = create_async_engine_from_settings(settings, use_null_pool=True)
    factory = create_session_factory(engine)
    try:
        async with session_scope(factory) as session:
            return await seed_brewnest_demo(session, dry_run=False)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Idempotent BrewNest Coffee Demo Mode seed script."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned seed operations without connecting to PostgreSQL.",
    )
    args = parser.parse_args()
    result = asyncio.run(_run_cli(dry_run=args.dry_run))
    print(json.dumps(result.model_dump(mode="json"), indent=2))


if __name__ == "__main__":
    main()
