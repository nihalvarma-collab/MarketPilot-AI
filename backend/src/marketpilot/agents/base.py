"""Shared contracts, input schemas, and base class for MarketPilot AI agents."""

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from marketpilot.llm import LLMProvider, LLMRequest, LLMResponse


class BusinessProfileInput(BaseModel):
    """Brand context shared across every agent in a campaign workflow."""

    model_config = ConfigDict(frozen=True)

    brand_name: str = Field(min_length=2, max_length=120)
    industry: str = Field(min_length=2, max_length=120)
    tagline: str = Field(default="", max_length=200)
    products_services: tuple[str, ...] = Field(min_length=1)
    target_markets: tuple[str, ...] = Field(min_length=1)
    brand_voice: tuple[str, ...] = Field(default=("clear", "helpful"))
    prohibited_claims: tuple[str, ...] = ()
    is_simulated: bool = True

    @field_validator("brand_name", "industry", "tagline")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        return value.strip()


class CampaignRequest(BaseModel):
    """Structured campaign request submitted by a user."""

    model_config = ConfigDict(frozen=True)

    campaign_goal: str = Field(min_length=5, max_length=500)
    budget_usd: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    duration_weeks: int = Field(default=4, ge=1, le=52)
    target_channels: tuple[str, ...] = ("instagram", "email", "blog_seo", "paid_search_sim")
    target_audience_hint: str = Field(default="", max_length=300)
    seed_key: str | None = Field(default=None, max_length=128)

    @field_validator("campaign_goal", "target_audience_hint")
    @classmethod
    def _strip_goal(cls, value: str) -> str:
        return value.strip()

    @field_validator("target_channels")
    @classmethod
    def _require_non_empty_channels(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(channel.strip().lower() for channel in value if channel.strip())
        if not cleaned:
            raise ValueError("At least one target channel is required.")
        return cleaned


class AgentOutput[T: BaseModel](BaseModel):
    """Standardized envelope emitted by every MarketPilot AI agent."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    artifact_id: str = Field(min_length=1, max_length=160)
    agent_id: str = Field(min_length=1, max_length=64)
    agent_version: str = Field(min_length=1, max_length=32)
    input_artifact_ids: tuple[str, ...] = ()
    payload: T
    assumptions: tuple[str, ...] = ()
    evidence_sources: tuple[str, ...] = ()
    risk_flags: tuple[str, ...] = ()
    requires_approval: bool = False
    suggested_next_agents: tuple[str, ...] = ()
    is_simulated: bool
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    estimated_cost_usd: Decimal = Field(ge=Decimal("0"))
    latency_ms: int = Field(ge=0)


class BaseAgent[TInput: BaseModel, TOutput: BaseModel](ABC):
    """Template base class keeping agent logic decoupled from any LLM vendor."""

    agent_id: ClassVar[str]
    agent_version: ClassVar[str] = "1.0.0"
    prompt_template_id: ClassVar[str]
    output_schema: ClassVar[type[BaseModel]]
    default_requires_approval: ClassVar[bool] = False
    suggested_next_agents: ClassVar[tuple[str, ...]] = ()

    @abstractmethod
    def build_request(
        self,
        agent_input: TInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[TOutput]:
        """Build a vendor-agnostic LLMRequest from structured agent input."""

    def post_process(
        self,
        agent_input: TInput,
        response: LLMResponse[TOutput],
    ) -> tuple[TOutput, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        """Validate domain rules and attach metadata flags.

        Returns:
            ``(payload, assumptions, evidence_sources, risk_flags, requires_approval)``
        """
        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Generated via simulated MockLLMProvider for Demo Mode; not live business data."
            )
            evidence_sources.append("synthetic_demo_data")
        return (
            response.parsed_output,
            tuple(assumptions),
            tuple(evidence_sources),
            (),
            self.default_requires_approval,
        )

    async def run(
        self,
        agent_input: TInput,
        *,
        llm_provider: LLMProvider,
        artifact_id: str,
        correlation_id: str | None = None,
        seed_key: str | None = None,
        input_artifact_ids: tuple[str, ...] = (),
    ) -> AgentOutput[TOutput]:
        """Execute one agent attempt through the configured LLMProvider."""
        request = self.build_request(
            agent_input,
            correlation_id=correlation_id,
            seed_key=seed_key,
        )
        response = await llm_provider.generate_structured(request)
        payload, assumptions, evidence_sources, risk_flags, requires_approval = self.post_process(
            agent_input,
            response,
        )
        return AgentOutput(
            artifact_id=artifact_id,
            agent_id=self.agent_id,
            agent_version=self.agent_version,
            input_artifact_ids=input_artifact_ids,
            payload=payload,
            assumptions=assumptions,
            evidence_sources=evidence_sources,
            risk_flags=risk_flags,
            requires_approval=requires_approval,
            suggested_next_agents=self.suggested_next_agents,
            is_simulated=response.is_simulated,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            estimated_cost_usd=response.estimated_cost_usd,
            latency_ms=response.latency_ms,
        )
