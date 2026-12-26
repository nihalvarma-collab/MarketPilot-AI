"""Analytics & Optimization Agent package."""

from marketpilot.agents.analytics_optimization.agent import AnalyticsOptimizationAgent
from marketpilot.agents.analytics_optimization.schemas import (
    AnalyticsOptimizationInput,
    AnalyticsOptimizationReport,
    ChannelPerformance,
    KpiPerformanceSummary,
    OptimizationExperiment,
    SimulatedChannelMetric,
)

__all__ = [
    "AnalyticsOptimizationAgent",
    "AnalyticsOptimizationInput",
    "AnalyticsOptimizationReport",
    "ChannelPerformance",
    "KpiPerformanceSummary",
    "OptimizationExperiment",
    "SimulatedChannelMetric",
]
