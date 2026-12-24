"""Market Research Agent implementation."""

import json

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.market_research.schemas import (
    MarketResearchInput,
    MarketResearchReport,
)
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock


class MarketResearchAgent(BaseAgent[MarketResearchInput, MarketResearchReport]):
    """Analyzes market trends, competitors, and opportunities without faking live data."""

    agent_id = "market_research"
    agent_version = "1.0.0"
    prompt_template_id = "market_research_v1"
    output_schema = MarketResearchReport
    suggested_next_agents = ("campaign_strategy",)

    def build_request(
        self,
        agent_input: MarketResearchInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[MarketResearchReport]:
        system_instructions = (
            "You are the Market Research Agent for MarketPilot AI. "
            "Analyze category trends, competitor positioning, and growth opportunities "
            "strictly based on the provided business data and campaign goal. "
            "Never present simulated or estimated assumptions as verified live facts. "
            "Return a JSON object matching MarketResearchReport."
        )
        context = (
            UntrustedContextBlock(
                label="business_profile",
                content=json.dumps(agent_input.business_profile.model_dump(mode="json")),
            ),
            UntrustedContextBlock(
                label="campaign_request",
                content=json.dumps(agent_input.campaign_request.model_dump(mode="json")),
            ),
        )
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=context,
            response_schema=MarketResearchReport,
            temperature=0.1,
            max_output_tokens=1500,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: MarketResearchInput,
        response: LLMResponse[MarketResearchReport],
    ) -> tuple[MarketResearchReport, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        payload = response.parsed_output
        if response.is_simulated and payload.data_origin != "simulated_demo":
            raise ValidationFailureError(
                "Simulated research output must be labeled data_origin='simulated_demo'.",
                code="MISLABELED_SIMULATED_DATA",
                retryable=False,
            )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Market trends and competitors are fictional Demo Mode fixtures, "
                "not live web or market research."
            )
            evidence_sources.append("synthetic_demo_data")
        else:
            evidence_sources.append("configured_research_sources")

        return payload, tuple(assumptions), tuple(evidence_sources), (), False
