"""Read-only AgentRegistry catalog endpoint for authenticated users."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from marketpilot.agents import build_default_registry
from marketpilot.api.deps import get_current_user
from marketpilot.db.models.identity import User

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])


class AgentCatalogItemResponse(BaseModel):
    """Public metadata view of one registered MarketPilot AI agent."""

    model_config = ConfigDict(frozen=True)

    agent_id: str
    display_name: str
    version: str
    status: str
    allowed_tools: list[str]
    requires_approval_for_outputs: bool
    phase_note: str


@router.get("", response_model=list[AgentCatalogItemResponse])
async def list_agents(
    _user: Annotated[User, Depends(get_current_user)],
) -> list[AgentCatalogItemResponse]:
    """Return all registered agents and their accurate active/planned lifecycle status."""
    registry = build_default_registry()
    return [
        AgentCatalogItemResponse(
            agent_id=meta.agent_id,
            display_name=meta.display_name,
            version=meta.version,
            status=meta.status,
            allowed_tools=list(meta.allowed_tools),
            requires_approval_for_outputs=meta.requires_approval_for_outputs,
            phase_note=meta.phase_note,
        )
        for meta in registry.list_all()
    ]
