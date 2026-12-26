"""Campaign Strategy Agent implementation with deterministic budget math checks."""

import json
from decimal import ROUND_HALF_UP, Decimal

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.campaign_strategy.schemas import (
    CampaignStrategyBrief,
    CampaignStrategyInput,
)
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock


class CampaignStrategyAgent(BaseAgent[CampaignStrategyInput, CampaignStrategyBrief]):
    """Translates business goals and research insights into an actionable campaign brief."""

    agent_id = "campaign_strategy"
    agent_version = "1.0.0"
    prompt_template_id = "campaign_strategy_v1"
    output_schema = CampaignStrategyBrief
    suggested_next_agents = ("content_copywriting",)

    def build_request(
        self,
        agent_input: CampaignStrategyInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[CampaignStrategyBrief]:
        system_instructions = (
            "You are the Campaign Strategy Agent for MarketPilot AI. "
            "Translate the market research report and campaign request into a clear "
            "positioning, channel allocation summing to exactly 100%, timeline, and KPI targets. "
            "Return a JSON object matching CampaignStrategyBrief."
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
        if agent_input.research_report is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="market_research_report",
                    content=json.dumps(agent_input.research_report.model_dump(mode="json")),
                )
            )
        if agent_input.audience_report is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="audience_persona_report",
                    content=json.dumps(agent_input.audience_report.model_dump(mode="json")),
                )
            )
        if agent_input.seo_plan is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="seo_keyword_plan",
                    content=json.dumps(agent_input.seo_plan.model_dump(mode="json")),
                )
            )
        context = tuple(blocks)
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=context,
            response_schema=CampaignStrategyBrief,
            temperature=0.2,
            max_output_tokens=1800,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: CampaignStrategyInput,
        response: LLMResponse[CampaignStrategyBrief],
    ) -> tuple[CampaignStrategyBrief, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        brief = response.parsed_output

        # Deterministic check: channel shares must total exactly 100%.
        total_share = sum(item.share_percent for item in brief.channel_plan)
        if total_share != 100:
            raise ValidationFailureError(
                f"Channel allocation shares must sum to 100%, got {total_share}%.",
                code="INVALID_BUDGET_ALLOCATION",
                details={"total_share_percent": total_share},
                retryable=True,
            )

        # Deterministic check: allocated budgets must match campaign budget_usd.
        expected_total = agent_input.campaign_request.budget_usd.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        allocated_total = sum(
            (item.allocated_budget_usd for item in brief.channel_plan),
            start=Decimal("0.00"),
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        risk_flags: list[str] = []
        if abs(allocated_total - expected_total) > Decimal("1.00"):
            raise ValidationFailureError(
                f"Allocated budget (${allocated_total}) does not match requested "
                f"budget (${expected_total}).",
                code="BUDGET_TOTAL_MISMATCH",
                details={
                    "expected_budget_usd": str(expected_total),
                    "allocated_budget_usd": str(allocated_total),
                },
                retryable=True,
            )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Strategy budget and KPI targets are simulated for Demo Mode (no real spend)."
            )
            evidence_sources.append("synthetic_demo_data")

        return brief, tuple(assumptions), tuple(evidence_sources), tuple(risk_flags), False
