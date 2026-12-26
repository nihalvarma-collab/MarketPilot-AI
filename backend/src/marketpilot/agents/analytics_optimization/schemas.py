"""Structured input/output schemas for the Analytics & Optimization Agent."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from marketpilot.agents.base import BusinessProfileInput, CampaignRequest
from marketpilot.agents.campaign_strategy.schemas import CampaignStrategyBrief


class SimulatedChannelMetric(BaseModel):
    """Input metric snapshot for a channel (simulated in Demo Mode)."""

    model_config = ConfigDict(frozen=True)

    channel: str = Field(min_length=2, max_length=64)
    impressions: int = Field(ge=0)
    clicks: int = Field(ge=0)
    conversions: int = Field(ge=0)
    spend_usd: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    revenue_usd: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    data_origin: Literal["simulated_demo", "live_analytics"] = "simulated_demo"


class AnalyticsOptimizationInput(BaseModel):
    """Structured context combining optional strategy brief and metric snapshots."""

    model_config = ConfigDict(frozen=True)

    business_profile: BusinessProfileInput
    campaign_request: CampaignRequest
    strategy_brief: CampaignStrategyBrief | None = None
    simulated_metrics: tuple[SimulatedChannelMetric, ...] = ()


class KpiPerformanceSummary(BaseModel):
    """Summary of one KPI against its illustrative target."""

    model_config = ConfigDict(frozen=True)

    metric: str = Field(min_length=2, max_length=100)
    target_value: str = Field(min_length=1, max_length=80)
    actual_value: str = Field(min_length=1, max_length=80)
    status: Literal["on_track", "at_risk", "below_target", "exceeded"]
    note: str = Field(min_length=5, max_length=240)


class ChannelPerformance(BaseModel):
    """Computed or fixture-supplied performance metrics for one marketing channel."""

    model_config = ConfigDict(frozen=True)

    channel: str = Field(min_length=2, max_length=64)
    impressions: int = Field(ge=0)
    clicks: int = Field(ge=0)
    conversions: int = Field(ge=0)
    ctr_percent: Decimal = Field(ge=Decimal("0"), max_digits=8, decimal_places=2)
    conversion_rate_percent: Decimal = Field(ge=Decimal("0"), max_digits=8, decimal_places=2)
    spend_usd: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    revenue_usd: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=2)
    roas: Decimal = Field(ge=Decimal("0"), max_digits=8, decimal_places=2)
    status: Literal["strong", "average", "underperforming"]


class OptimizationExperiment(BaseModel):
    """Suggested next-cycle experiment for optimization."""

    model_config = ConfigDict(frozen=True)

    experiment_id: str = Field(min_length=2, max_length=64)
    channel: str = Field(min_length=2, max_length=64)
    hypothesis: str = Field(min_length=10, max_length=320)
    metric_to_watch: str = Field(min_length=2, max_length=80)
    duration_days: int = Field(ge=1, le=90)


class AnalyticsOptimizationReport(BaseModel):
    """Validated simulated analytics review and budget reallocation proposals."""

    model_config = ConfigDict(frozen=True)

    kpi_summaries: tuple[KpiPerformanceSummary, ...] = Field(min_length=1)
    channel_performance: tuple[ChannelPerformance, ...] = Field(min_length=1)
    performance_insights: tuple[str, ...] = Field(min_length=1)
    underperforming_channels: tuple[str, ...] = ()
    optimization_recommendations: tuple[str, ...] = Field(min_length=1)
    experiments: tuple[OptimizationExperiment, ...] = Field(min_length=1)
    data_origin: Literal["simulated_demo", "live_analytics"]
