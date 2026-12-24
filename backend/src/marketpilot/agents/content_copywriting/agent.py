"""Content & Copywriting Agent implementation with prohibited-claim screening."""

import json

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.content_copywriting.schemas import (
    ContentCopywritingInput,
    ContentPackage,
)
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock


class ContentCopywritingAgent(BaseAgent[ContentCopywritingInput, ContentPackage]):
    """Drafts channel-ready marketing copy aligned with brand voice and strategy."""

    agent_id = "content_copywriting"
    agent_version = "1.0.0"
    prompt_template_id = "content_copywriting_v1"
    output_schema = ContentPackage
    default_requires_approval = True
    suggested_next_agents = ()

    def build_request(
        self,
        agent_input: ContentCopywritingInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[ContentPackage]:
        system_instructions = (
            "You are the Content & Copywriting Agent for MarketPilot AI. "
            "Draft clear, brand-aligned marketing copy assets grounded in the campaign strategy "
            "brief and research report. Never include prohibited claims or publish externally. "
            "Return a JSON object matching ContentPackage."
        )
        context = (
            UntrustedContextBlock(
                label="business_profile",
                content=json.dumps(agent_input.business_profile.model_dump(mode="json")),
            ),
            UntrustedContextBlock(
                label="strategy_brief",
                content=json.dumps(agent_input.strategy_brief.model_dump(mode="json")),
            ),
            UntrustedContextBlock(
                label="market_research_summary",
                content=agent_input.research_report.market_summary,
            ),
        )
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=context,
            response_schema=ContentPackage,
            temperature=0.4,
            max_output_tokens=2200,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: ContentCopywritingInput,
        response: LLMResponse[ContentPackage],
    ) -> tuple[ContentPackage, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        package = response.parsed_output

        # Lightweight deterministic screening against business prohibited claims.
        # Full Brand Safety & Compliance Agent is planned for Phase 8.
        risk_flags: list[str] = []
        prohibited = [
            claim.strip().lower()
            for claim in agent_input.business_profile.prohibited_claims
            if claim.strip()
        ]
        for asset in package.assets:
            combined = f"{asset.headline} {asset.body} {asset.cta}".lower()
            for claim in prohibited:
                if claim in combined:
                    risk_flags.append(
                        f"prohibited_claim:{asset.asset_id}:{claim}"
                    )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Copy assets are simulated drafts for Demo Mode; nothing has been published."
            )
            evidence_sources.append("synthetic_demo_data")

        return package, tuple(assumptions), tuple(evidence_sources), tuple(risk_flags), True
