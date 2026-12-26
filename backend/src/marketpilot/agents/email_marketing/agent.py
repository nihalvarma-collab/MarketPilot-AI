"""Email Marketing Agent implementation (drafts only — never sends emails)."""

import json

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.email_marketing.schemas import (
    EmailMarketingInput,
    EmailSequencePlan,
)
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock
from marketpilot.validation import check_prohibited_claims


class EmailMarketingAgent(BaseAgent[EmailMarketingInput, EmailSequencePlan]):
    """Prepares email sequences, subject/preview A/B variants, and simulated payloads."""

    agent_id = "email_marketing"
    agent_version = "1.0.0"
    prompt_template_id = "email_marketing_v1"
    output_schema = EmailSequencePlan
    default_requires_approval = True
    suggested_next_agents = ("brand_safety",)

    def build_request(
        self,
        agent_input: EmailMarketingInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[EmailSequencePlan]:
        system_instructions = (
            "You are the Email Marketing Agent for MarketPilot AI. "
            "Draft a concise 2-step email sequence covering launch/promotional messaging with "
            "audience segments, subject lines, preview text, A/B variants, cadence notes, and "
            "simulated_action_payloads targeting tool_name='sim_send_email' only. "
            "Never send real emails or present drafts as delivered. "
            "Strictly satisfy EmailSequencePlan JSON schema: "
            "top-level audience_segments, subject_lines, preview_text, email_body, and "
            "send_cadence MUST all be non-empty JSON arrays of strings (never single strings). "
            "Each item in email_sequences must include email_id, sequence_type (lowercase enum: "
            "'welcome' | 'product_launch' | 'promotional' | 'reminder'), audience_segment "
            "(2-120 chars), subject_line (3-160 chars), preview_text (5-200 chars), "
            "email_body (10-4000 chars), cta (2-120 chars), send_day_offset (integer 0-365), "
            "variants (array of {variant_label, subject_line, preview_text, cta}), "
            "requires_approval (true). "
            "Each item in simulated_action_payloads MUST explicitly include "
            "tool_name='sim_send_email', action_type='email_send', is_simulated=true, "
            "email_id, audience_segment, subject_line (3-160 chars), and "
            "preview_text (5-200 chars)."
        )
        blocks = [
            UntrustedContextBlock(
                label="business_profile",
                content=json.dumps(agent_input.business_profile.model_dump(mode="json")),
            ),
            UntrustedContextBlock(
                label="strategy_brief",
                content=json.dumps(agent_input.strategy_brief.model_dump(mode="json")),
            ),
        ]
        if agent_input.content_package is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="content_package",
                    content=json.dumps(agent_input.content_package.model_dump(mode="json")),
                )
            )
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
            response_schema=EmailSequencePlan,
            temperature=0.3,
            max_output_tokens=2400,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: EmailMarketingInput,
        response: LLMResponse[EmailSequencePlan],
    ) -> tuple[EmailSequencePlan, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        plan = response.parsed_output
        if response.is_simulated and not plan.is_simulated:
            raise ValidationFailureError(
                "Simulated email plan must be marked is_simulated=True.",
                code="MISLABELED_SIMULATED_DATA",
                retryable=False,
            )

        texts_by_source: dict[str, str] = {}
        for step in plan.email_sequences:
            variant_text = " ".join(
                f"{v.subject_line} {v.preview_text} {v.cta}" for v in step.variants
            )
            texts_by_source[step.email_id] = (
                f"{step.subject_line} {step.preview_text} {step.email_body} "
                f"{step.cta} {variant_text}"
            )
        safety_report = check_prohibited_claims(
            texts_by_source,
            agent_input.business_profile.prohibited_claims,
        )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Email sequences and simulated_action_payloads are Demo Mode drafts only; "
                "no emails were sent."
            )
            evidence_sources.append("synthetic_demo_data")

        # Email drafts always require human approval prior to simulated send.
        return plan, tuple(assumptions), tuple(evidence_sources), safety_report.risk_flags, True
