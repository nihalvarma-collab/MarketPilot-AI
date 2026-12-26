"""Social Media Agent implementation (drafts only — never executes publishing)."""

import json

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.social_media.schemas import SocialMediaInput, SocialMediaPlan
from marketpilot.core.errors import ValidationFailureError
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock
from marketpilot.validation import check_prohibited_claims


class SocialMediaAgent(BaseAgent[SocialMediaInput, SocialMediaPlan]):
    """Prepares platform-specific social drafts and simulated publishing payloads."""

    agent_id = "social_media"
    agent_version = "1.0.0"
    prompt_template_id = "social_media_v1"
    output_schema = SocialMediaPlan
    default_requires_approval = True
    suggested_next_agents = ("brand_safety",)

    def build_request(
        self,
        agent_input: SocialMediaInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[SocialMediaPlan]:
        system_instructions = (
            "You are the Social Media Agent for MarketPilot AI. "
            "Draft 2-3 concise platform-specific social media posts, captions, hashtags, "
            "schedule notes, and simulated_action_payloads targeting "
            "tool_name='sim_publish_social' only. Never invoke real publishing tools or "
            "present drafts as published posts. "
            "Strictly satisfy SocialMediaPlan JSON schema: "
            "top-level fields platform (2-64 chars), posts (non-empty array), captions "
            "(non-empty string array), hashtags (string array), content_type (2-64 chars), "
            "schedule_notes (non-empty string array), campaign_alignment (10-400 chars), "
            "simulated_action_payloads (non-empty array), is_simulated (true). "
            "Each item in posts must include post_id, platform (lowercase enum: "
            "'instagram' | 'facebook' | 'linkedin' | 'x' | 'tiktok'), content_type, "
            "caption (10-2200 chars), hashtags (array), schedule_note (5-200 chars), "
            "cta (2-120 chars), requires_approval (true). "
            "Each item in simulated_action_payloads MUST explicitly include "
            "tool_name='sim_publish_social', action_type='social_post', is_simulated=true, "
            "post_id, lowercase platform enum, caption (10-2200 chars), and hashtags (array)."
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
        if agent_input.creative_brief is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="creative_brief",
                    content=json.dumps(agent_input.creative_brief.model_dump(mode="json")),
                )
            )
        return LLMRequest(
            prompt_template_id=self.prompt_template_id,
            agent_id=self.agent_id,
            system_instructions=system_instructions,
            untrusted_context=tuple(blocks),
            response_schema=SocialMediaPlan,
            temperature=0.35,
            max_output_tokens=2200,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: SocialMediaInput,
        response: LLMResponse[SocialMediaPlan],
    ) -> tuple[SocialMediaPlan, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        plan = response.parsed_output
        if response.is_simulated and not plan.is_simulated:
            raise ValidationFailureError(
                "Simulated social media plan must be marked is_simulated=True.",
                code="MISLABELED_SIMULATED_DATA",
                retryable=False,
            )

        texts_by_source = {
            post.post_id: f"{post.caption} {' '.join(post.hashtags)} {post.cta}"
            for post in plan.posts
        }
        safety_report = check_prohibited_claims(
            texts_by_source,
            agent_input.business_profile.prohibited_claims,
        )

        assumptions: list[str] = []
        evidence_sources: list[str] = []
        if response.is_simulated:
            assumptions.append(
                "Social media posts and simulated_action_payloads are Demo Mode drafts only; "
                "no post was published externally."
            )
            evidence_sources.append("synthetic_demo_data")

        # Social drafts always require human approval prior to simulated publishing.
        return plan, tuple(assumptions), tuple(evidence_sources), safety_report.risk_flags, True
