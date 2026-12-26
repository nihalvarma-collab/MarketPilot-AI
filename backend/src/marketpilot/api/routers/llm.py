"""Dual-provider LLM configuration and safe availability verification endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from marketpilot.api.deps import (
    get_current_user,
    get_db_session,
    get_llm_provider_manager,
)
from marketpilot.core.config import LLMProviderName
from marketpilot.core.errors import AuthorizationError
from marketpilot.core.tenant import Role
from marketpilot.db.models.identity import User
from marketpilot.db.repositories import OrganizationMembershipRepository
from marketpilot.llm.manager import LLMProviderManager, LLMProvidersStatus

router = APIRouter(prefix="/api/v1/llm", tags=["llm"])


class LLMProviderSelectRequest(BaseModel):
    """Switch active LLM provider server-side; forbids client-supplied API keys."""

    model_config = ConfigDict(extra="forbid")

    provider: LLMProviderName


class LLMVerifyRequest(BaseModel):
    """Optional provider target for metadata-only verification (0 generation tokens)."""

    model_config = ConfigDict(extra="forbid")

    provider: LLMProviderName | None = None


async def _require_provider_admin(
    user: User,
    session: AsyncSession,
) -> None:
    """Allow provider switching only for users holding Admin or Owner role in an org."""
    memberships = await OrganizationMembershipRepository(session).list_for_user(user.id)
    if not any(m.role in (Role.ADMIN.value, Role.OWNER.value) for m in memberships):
        raise AuthorizationError(
            "Switching the LLM provider requires Admin or Owner role.",
            code="PROVIDER_SWITCH_FORBIDDEN",
        )


@router.get("/status", response_model=LLMProvidersStatus)
async def get_llm_status(
    _user: Annotated[User, Depends(get_current_user)],
    manager: Annotated[LLMProviderManager, Depends(get_llm_provider_manager)],
) -> LLMProvidersStatus:
    """Return secret-free Mock/Gemini configuration and verification status."""
    return manager.get_status()


@router.post("/verify", response_model=LLMProvidersStatus)
async def verify_llm_provider(
    _user: Annotated[User, Depends(get_current_user)],
    manager: Annotated[LLMProviderManager, Depends(get_llm_provider_manager)],
    body: LLMVerifyRequest | None = None,
) -> LLMProvidersStatus:
    """Verify provider availability safely using metadata lookup (zero generation tokens)."""
    target = body.provider if body is not None else None
    return await manager.verify_provider(target)


@router.patch("/provider", response_model=LLMProvidersStatus)
async def select_llm_provider(
    body: LLMProviderSelectRequest,
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    manager: Annotated[LLMProviderManager, Depends(get_llm_provider_manager)],
) -> LLMProvidersStatus:
    """Switch active provider between Mock and Gemini (never accepts API keys)."""
    await _require_provider_admin(user, session)
    status_snapshot = manager.select_provider(body.provider)
    request.app.state.llm_provider = manager.get_active_provider()
    return status_snapshot
