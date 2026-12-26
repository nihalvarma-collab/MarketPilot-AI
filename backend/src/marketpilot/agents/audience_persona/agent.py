"""Audience Persona Agent implementation."""

import json

from marketpilot.agents.audience_persona.schemas import (
    AudiencePersonaInput,
    AudiencePersonaReport,
)
from marketpilot.agents.base import BaseAgent
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock


class AudiencePersonaAgent(BaseAgent[AudiencePersonaInput, AudiencePersonaReport]):
    """Builds Ideal Customer Profiles, personas, objections, and messaging angles."""

    agent_id = "audience_persona"
    agent_version = "1.0.0"
    prompt_template_id = "audience_persona_v1"
    output_schema = AudiencePersonaReport
    suggested_next_agents = ("campaign_strategy",)

    def build_request(
        self,
        agent_input: AudiencePersonaInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[AudiencePersonaReport]:
        system_instructions = (
            "You are the Audience Persona Agent for MarketPilot AI. "
            "Identify target customer segments, personas, goals, pain points, buying objections, "
            "messaging angles, and channel preferences grounded in the supplied context. "
            "Never present simulated personas as real customer survey data. "
            "Return a JSON object matching AudiencePersonaReport."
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
            UntrustedContextBlock(
                label="market_research_report",
                content=json.dumps(agent_input.research_report.model_dump(mode="json")),
            ),
        )
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=context,
            response_schema=AudiencePersonaReport,
            temperature=0.2,
            max_output_tokens=1800,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: AudiencePersonaInput,
        response: LLMResponse[AudiencePersonaReport],
    ) -> tuple[AudiencePersonaReport, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        payload = response.parsed_output
        if response.is_simulated and payload.data_origin != "simulated_demo":
            raise ValidationFailureError(
                "Simulated persona output must be labeled data_origin='simulated_demo'.",
                code="MISLABELED_SIMULATED_DATA",
                retryable=False,
            )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Audience personas and demographics are fictional Demo Mode fixtures, "
                "not live customer survey or CRM data."
            )
            evidence_sources.append("synthetic_demo_data")
        else:
            evidence_sources.append("configured_audience_sources")

        return payload, tuple(assumptions), tuple(evidence_sources), (), False
