"""CLI runner to execute the Phase 3 BrewNest Coffee workflow in Mock Mode."""

import argparse
import asyncio
import json

from marketpilot.core.config import Settings
from marketpilot.demo import (
    create_brewnest_mock_fixtures,
    create_demo_tenant_context,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)
from marketpilot.llm import create_llm_provider
from marketpilot.orchestration import FinalWorkflowOutput, MasterOrchestrator, WorkflowInput


def _format_summary(result: FinalWorkflowOutput) -> str:
    lines = [
        "=" * 68,
        "MARKETPILOT AI — PHASE 3 ORCHESTRATOR (SIMULATED DEMO MODE)",
        "=" * 68,
        f"Workflow Run ID : {result.workflow_run_id}",
        f"Status          : {result.status.value.upper()}",
        f"Workspace Mode  : {result.workspace_mode.value.upper()} "
        f"(is_simulated={result.is_simulated})",
        f"Brand           : {result.brand_name}",
        f"Goal            : {result.campaign_goal}",
        f"Approval Needed : {result.requires_approval}",
        f"Tokens / Cost   : {result.total_input_tokens} in / "
        f"{result.total_output_tokens} out / ${result.total_estimated_cost_usd}",
        f"Steps Executed  : {result.step_count}",
    ]
    if result.warnings:
        lines.append("\nWarnings:")
        for warning in result.warnings:
            lines.append(f"  - {warning}")
    if result.research_report:
        lines.append("\n[1] Market Research (SIMULATED)")
        lines.append(f"  {result.research_report.market_summary}")
    if result.strategy_brief:
        lines.append("\n[2] Campaign Strategy (SIMULATED)")
        lines.append(f"  Campaign : {result.strategy_brief.campaign_name}")
        for alloc in result.strategy_brief.channel_plan:
            lines.append(
                f"  - {alloc.channel}: {alloc.share_percent}% (${alloc.allocated_budget_usd})"
            )
    if result.content_package:
        lines.append("\n[3] Content & Copywriting Drafts (SIMULATED — NOT PUBLISHED)")
        for asset in result.content_package.assets:
            lines.append(f"  - [{asset.channel}] {asset.headline} | CTA: {asset.cta}")
    if result.risk_flags:
        lines.append("\nRisk Flags:")
        for flag in result.risk_flags:
            lines.append(f"  - {flag}")
    if result.error:
        lines.append("\nError:")
        lines.append(f"  {json.dumps(result.error)}")
    lines.append("=" * 68)
    return "\n".join(lines)


async def _run_demo(*, strategy_only: bool) -> FinalWorkflowOutput:
    settings = Settings(_env_file=None, llm_provider="mock", demo_mode=True)
    provider = create_llm_provider(settings, mock_fixtures=create_brewnest_mock_fixtures())
    orchestrator = MasterOrchestrator(llm_provider=provider, settings=settings)

    workflow_input = WorkflowInput(
        tenant_context=create_demo_tenant_context(),
        business_profile=get_brewnest_profile(),
        campaign_request=get_default_brewnest_campaign_request(),
        correlation_id="cli_demo_brewnest",
        include_copywriting=not strategy_only,
        max_retries_per_agent=settings.max_retries_per_agent,
        max_agent_steps=settings.max_agent_steps_per_run,
    )
    return await orchestrator.run(workflow_input)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the MarketPilot AI Phase 3 BrewNest Coffee workflow in Mock Mode."
    )
    parser.add_argument(
        "--format",
        choices=("summary", "json"),
        default="summary",
        help="Output format (default: summary).",
    )
    parser.add_argument(
        "--strategy-only",
        action="store_true",
        help="Stop after Campaign Strategy (exercises conditional routing).",
    )
    args = parser.parse_args()

    result = asyncio.run(_run_demo(strategy_only=args.strategy_only))
    if args.format == "json":
        print(json.dumps(result.model_dump(mode="json"), indent=2))
    else:
        print(_format_summary(result))


if __name__ == "__main__":
    main()
