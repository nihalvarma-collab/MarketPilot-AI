"""Analytics & Optimization Agent implementation (strictly simulated in Demo Mode)."""

import json

from marketpilot.agents.analytics_optimization.schemas import (
    AnalyticsOptimizationInput,
    AnalyticsOptimizationReport,
)
from marketpilot.agents.base import BaseAgent
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock


class AnalyticsOptimizationAgent(
    BaseAgent[AnalyticsOptimizationInput, AnalyticsOptimizationReport]
):
    """Evaluates simulated channel metrics, KPI progress, and optimization experiments."""

    agent_id = "analytics_optimization"
    agent_version = "1.0.0"
    prompt_template_id = "analytics_optimization_v1"
    output_schema = AnalyticsOptimizationReport
    suggested_next_agents = ()

    def build_request(
        self,
        agent_input: AnalyticsOptimizationInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[AnalyticsOptimizationReport]:
        system_instructions = (
            "You are the Analytics & Optimization Agent for MarketPilot AI. "
            "Analyze supplied simulated metrics, summarize KPI performance, identify "
            "underperforming channels, propose budget optimization suggestions, and suggest "
            "next-cycle experiments. Never present simulated Demo Mode metrics as real "
            "advertising performance. Return a JSON object matching AnalyticsOptimizationReport."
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
        ]
        if agent_input.strategy_brief is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="strategy_brief",
                    content=json.dumps(agent_input.strategy_brief.model_dump(mode="json")),
                )
            )
        if agent_input.simulated_metrics:
            blocks.append(
                UntrustedContextBlock(
                    label="simulated_metrics",
                    content=json.dumps(
                        [m.model_dump(mode="json") for m in agent_input.simulated_metrics]
                    ),
                )
            )
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=tuple(blocks),
            response_schema=AnalyticsOptimizationReport,
            temperature=0.1,
            max_output_tokens=2000,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: AnalyticsOptimizationInput,
        response: LLMResponse[AnalyticsOptimizationReport],
    ) -> tuple[
        AnalyticsOptimizationReport,
        tuple[str, ...],
        tuple[str, ...],
        tuple[str, ...],
        bool,
    ]:
        report = response.parsed_output
        if response.is_simulated and report.data_origin != "simulated_demo":
            raise ValidationFailureError(
                "Simulated analytics output must be labeled data_origin='simulated_demo'.",
                code="MISLABELED_SIMULATED_DATA",
                retryable=False,
            )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "All KPI actuals, CTR, conversion rates, spend, and ROAS metrics are "
                "fictional Demo Mode simulations — not live ad-platform analytics."
            )
            evidence_sources.append("synthetic_demo_data")
        else:
            evidence_sources.append("configured_analytics_sources")

        return report, tuple(assumptions), tuple(evidence_sources), (), False
