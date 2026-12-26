"""SEO Keyword Agent implementation."""

import json

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.seo_keyword.schemas import SeoKeywordInput, SeoKeywordPlan
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock


class SeoKeywordAgent(BaseAgent[SeoKeywordInput, SeoKeywordPlan]):
    """Generates keyword clusters, search intent maps, meta tags, and linking notes."""

    agent_id = "seo_keyword"
    agent_version = "1.0.0"
    prompt_template_id = "seo_keyword_v1"
    output_schema = SeoKeywordPlan
    suggested_next_agents = ("campaign_strategy",)

    def build_request(
        self,
        agent_input: SeoKeywordInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[SeoKeywordPlan]:
        system_instructions = (
            "You are the SEO Keyword Agent for MarketPilot AI. "
            "Produce keyword clusters, search intent classifications, pillar and cluster topics, "
            "meta titles, meta descriptions, and internal linking guidance grounded in the "
            "provided context. Never present simulated search volumes as live SEO data. "
            "Return a JSON object matching SeoKeywordPlan."
        )
        blocks = [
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
        ]
        if agent_input.audience_report is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="audience_persona_report",
                    content=json.dumps(agent_input.audience_report.model_dump(mode="json")),
                )
            )
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=tuple(blocks),
            response_schema=SeoKeywordPlan,
            temperature=0.1,
            max_output_tokens=2000,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: SeoKeywordInput,
        response: LLMResponse[SeoKeywordPlan],
    ) -> tuple[SeoKeywordPlan, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        plan = response.parsed_output
        if response.is_simulated and plan.data_origin != "simulated_demo":
            raise ValidationFailureError(
                "Simulated SEO output must be labeled data_origin='simulated_demo'.",
                code="MISLABELED_SIMULATED_DATA",
                retryable=False,
            )

        primary_lower = {kw.strip().lower() for kw in plan.primary_keywords}
        missing_cluster_kw = [
            cluster.primary_keyword
            for cluster in plan.keyword_clusters
            if cluster.primary_keyword.strip().lower() not in primary_lower
        ]
        if missing_cluster_kw:
            raise ValidationFailureError(
                "Every keyword cluster primary_keyword must appear in primary_keywords.",
                code="INVALID_SEO_KEYWORD_PLAN",
                details={"missing_keywords": missing_cluster_kw},
                retryable=True,
            )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Keyword clusters and monthly search volumes are fictional Demo Mode fixtures, "
                "not live Search Console or SEO provider data."
            )
            evidence_sources.append("synthetic_demo_data")
        else:
            evidence_sources.append("configured_seo_sources")

        return plan, tuple(assumptions), tuple(evidence_sources), (), False
