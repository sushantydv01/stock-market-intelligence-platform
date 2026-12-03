"""Portfolio analytics module: validation, buy-and-hold/rebalancing simulation, and risk."""

from market_intelligence.portfolio.analytics import (
    PortfolioAnalyticsBundle,
    analyze_portfolio_performance,
)
from market_intelligence.portfolio.engine import (
    AssetAllocationSummary,
    PortfolioSimulationResult,
    simulate_portfolio,
)
from market_intelligence.portfolio.validation import (
    DEFAULT_INITIAL_CAPITAL,
    VALID_REBALANCING_STRATEGIES,
    WEIGHT_SUM_TOLERANCE,
    AlignedPricePanel,
    PortfolioHoldingInput,
    RebalancingStrategy,
    TickerCoverageStats,
    align_portfolio_price_matrix,
    validate_portfolio_inputs,
)

__all__ = [
    "AlignedPricePanel",
    "AssetAllocationSummary",
    "DEFAULT_INITIAL_CAPITAL",
    "PortfolioAnalyticsBundle",
    "PortfolioHoldingInput",
    "PortfolioSimulationResult",
    "RebalancingStrategy",
    "TickerCoverageStats",
    "VALID_REBALANCING_STRATEGIES",
    "WEIGHT_SUM_TOLERANCE",
    "align_portfolio_price_matrix",
    "analyze_portfolio_performance",
    "simulate_portfolio",
    "validate_portfolio_inputs",
]
