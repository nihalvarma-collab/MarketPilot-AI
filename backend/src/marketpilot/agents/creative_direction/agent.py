"""Creative Direction Agent implementation (text-only briefs, no paid image APIs)."""

import json

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.creative_direction.schemas import (
    CreativeBriefPackage,
    CreativeDirectionInput,
)
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock
from marketpilot.validation import check_prohibited_claims


class CreativeDirectionAgent(BaseAgent[CreativeDirectionInput, CreativeBriefPackage]):
    """Produces visual campaign concepts, shot lists, palettes, and image prompts."""

    agent_id = "creative_direction"
    agent_version = "1.0.0"
    prompt_template_id = "creative_direction_v1"
    output_schema = CreativeBriefPackage
    default_requires_approval = True
    suggested_next_agents = ("social_media", "brand_safety")

    def build_request(
        self,
        agent_input: CreativeDirectionInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[CreativeBriefPackage]:
        system_instructions = (
            "You are the Creative Direction Agent for MarketPilot AI. "
            "Produce text-based visual concepts, color palette guidance, typography direction, "
            "composition notes, shot list requirements, and image-generation prompts. "
            "Do not claim real photography shoots or generated binaries exist. "
            "Return a JSON object matching CreativeBriefPackage."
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
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=tuple(blocks),
            response_schema=CreativeBriefPackage,
            temperature=0.4,
            max_output_tokens=2000,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: CreativeDirectionInput,
        response: LLMResponse[CreativeBriefPackage],
    ) -> tuple[CreativeBriefPackage, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        brief = response.parsed_output
        if response.is_simulated and not brief.is_simulated:
            raise ValidationFailureError(
                "Simulated creative brief must be marked is_simulated=True.",
                code="MISLABELED_SIMULATED_DATA",
                retryable=False,
            )

        texts_by_source = {
            concept.concept_id: (
                f"{concept.title} {concept.visual_direction} "
                f"{concept.composition_note} {concept.image_prompt}"
            )
            for concept in brief.concepts
        }
        texts_by_source["creative_rationale"] = brief.creative_rationale
        safety_report = check_prohibited_claims(
            texts_by_source,
            agent_input.business_profile.prohibited_claims,
        )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Creative briefs and image prompts are text-only Demo Mode drafts; "
                "no paid image-generation API was called."
            )
            evidence_sources.append("synthetic_demo_data")

        return brief, tuple(assumptions), tuple(evidence_sources), safety_report.risk_flags, True
