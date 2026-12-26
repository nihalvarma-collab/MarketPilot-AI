"""Brand Safety & Compliance Agent with non-overridable deterministic blocking."""

import json

from marketpilot.agents.base import BaseAgent
from marketpilot.agents.brand_safety.schemas import (
    BrandSafetyReviewFinding,
    BrandSafetyReviewInput,
    BrandSafetyReviewReport,
)
from marketpilot.llm import LLMRequest, LLMResponse, UntrustedContextBlock
from marketpilot.validation import check_prohibited_claims


def _collect_review_texts(agent_input: BrandSafetyReviewInput) -> dict[str, str]:
    """Collect all upstream copy, social, email, and creative text blocks by source ID."""
    texts: dict[str, str] = {}
    if agent_input.content_package is not None:
        for asset in agent_input.content_package.assets:
            texts[f"copy:{asset.asset_id}"] = f"{asset.headline} {asset.body} {asset.cta}"
    if agent_input.social_plan is not None:
        for post in agent_input.social_plan.posts:
            texts[f"social:{post.post_id}"] = (
                f"{post.caption} {' '.join(post.hashtags)} {post.cta}"
            )
    if agent_input.email_plan is not None:
        for step in agent_input.email_plan.email_sequences:
            variants_text = " ".join(
                f"{v.subject_line} {v.preview_text} {v.cta}" for v in step.variants
            )
            texts[f"email:{step.email_id}"] = (
                f"{step.subject_line} {step.preview_text} {step.email_body} "
                f"{step.cta} {variants_text}"
            )
    if agent_input.creative_brief is not None:
        texts["creative:rationale"] = agent_input.creative_brief.creative_rationale
        for concept in agent_input.creative_brief.concepts:
            texts[f"creative:{concept.concept_id}"] = (
                f"{concept.title} {concept.visual_direction} "
                f"{concept.composition_note} {concept.image_prompt}"
            )
    return texts


class BrandSafetyAgent(BaseAgent[BrandSafetyReviewInput, BrandSafetyReviewReport]):
    """Reviews all generated content; deterministic safety blocks cannot be overridden."""

    agent_id = "brand_safety"
    agent_version = "1.0.0"
    prompt_template_id = "brand_safety_v1"
    output_schema = BrandSafetyReviewReport
    suggested_next_agents = ("analytics_optimization",)

    def build_request(
        self,
        agent_input: BrandSafetyReviewInput,
        *,
        correlation_id: str | None = None,
        seed_key: str | None = None,
    ) -> LLMRequest[BrandSafetyReviewReport]:
        system_instructions = (
            "You are the Brand Safety & Compliance Agent for MarketPilot AI. "
            "Review all supplied draft copy, social posts, emails, and creative briefs for "
            "brand voice alignment, misleading or unsupported claims, and policy risks. "
            "Note: deterministic prohibited-claim checks also run outside this prompt and "
            "cannot be overridden. Return a JSON object matching BrandSafetyReviewReport."
        )
        blocks = [
            UntrustedContextBlock(
                label="business_profile",
                content=json.dumps(agent_input.business_profile.model_dump(mode="json")),
            )
        ]
        if agent_input.content_package is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="content_package",
                    content=json.dumps(agent_input.content_package.model_dump(mode="json")),
                )
            )
        if agent_input.social_plan is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="social_plan",
                    content=json.dumps(agent_input.social_plan.model_dump(mode="json")),
                )
            )
        if agent_input.email_plan is not None:
            blocks.append(
                UntrustedContextBlock(
                    label="email_plan",
                    content=json.dumps(agent_input.email_plan.model_dump(mode="json")),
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
            response_schema=BrandSafetyReviewReport,
            temperature=0.0,
            max_output_tokens=1800,
            correlation_id=correlation_id,
            seed_key=seed_key or agent_input.campaign_request.seed_key,
        )

    def post_process(
        self,
        agent_input: BrandSafetyReviewInput,
        response: LLMResponse[BrandSafetyReviewReport],
    ) -> tuple[BrandSafetyReviewReport, tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]:
        llm_report = response.parsed_output
        texts_by_source = _collect_review_texts(agent_input)

        # Deterministic validator runs COMPLETELY OUTSIDE the LLM prompt.
        det_report = check_prohibited_claims(
            texts_by_source,
            agent_input.business_profile.prohibited_claims,
        )
        det_findings = tuple(
            BrandSafetyReviewFinding(
                source_id=f.source_id,
                category=f.rule,
                severity="critical",
                message=f"Deterministic rule matched prohibited phrase '{f.phrase}'.",
                excerpt=f.phrase,
            )
            for f in det_report.findings
        )
        merged_findings = tuple(llm_report.findings) + det_findings
        merged_flags = tuple(
            dict.fromkeys((*llm_report.deterministic_risk_flags, *det_report.risk_flags))
        )
        merged_sources = tuple(
            dict.fromkeys((*llm_report.content_sources_reviewed, *texts_by_source.keys()))
        )

        # Non-overridable verdict: deterministic block ALWAYS wins over LLM decision.
        decision = llm_report.decision
        summary = llm_report.reviewer_summary
        requires_approval = False
        if not det_report.passed:
            decision = "blocked"
            requires_approval = True
            summary = (
                "BLOCKED by deterministic prohibited-claim check "
                f"({len(det_findings)} finding(s)). "
                "LLM output cannot override this block."
            )
        elif decision in ("blocked", "needs_revision"):
            requires_approval = True

        final_report = llm_report.model_copy(
            update={
                "decision": decision,
                "findings": merged_findings,
                "deterministic_risk_flags": merged_flags,
                "content_sources_reviewed": merged_sources,
                "reviewer_summary": summary,
            }
        )

        assumptions: list[str] = []
        evidence_sources: list[str] = ["deterministic_prohibited_claim_validator"]
        if response.is_simulated:
            assumptions.append(
                "Qualitative brand-safety commentary uses MockLLMProvider; deterministic "
                "prohibited-claim screening ran directly against all generated text blocks."
            )
            evidence_sources.append("synthetic_demo_data")

        return (
            final_report,
            tuple(assumptions),
            tuple(evidence_sources),
            merged_flags,
            requires_approval,
        )
