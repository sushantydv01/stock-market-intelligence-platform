"""Pydantic request and response schemas for Milestone 7 portfolio analytics."""

from __future__ import annotations

from datetime import date
from typing import Literal

from apps.api.schemas.analytics import DrawdownEpisodeItem
from pydantic import BaseModel, Field

RebalancingStrategyLiteral = Literal["buy_and_hold", "monthly", "quarterly", "annual"]

PORTFOLIO_DISCLAIMER = (
    "Hypothetical historical portfolio simulation strictly for quantitative research. "
    "Results use Adjusted Close prices as a total-return proxy and exclude brokerage "
    "commissions, slippage, taxes, cash dividends, and market impact. Not investment advice."
)


class PortfolioAllocationInput(BaseModel):
    """Single instrument target weight allocation."""

    ticker: str = Field(..., min_length=1, max_length=15)
    weight: float = Field(..., description="Target allocation fraction in [0.0, 1.0].")


class PortfolioAnalyzeRequest(BaseModel):
    """Request body for portfolio validation and single-portfolio simulation."""

    name: str | None = Field(default=None, max_length=80)
    allocations: list[PortfolioAllocationInput] = Field(..., min_length=1, max_length=25)
    start_date: date | None = None
    end_date: date | None = None
    initial_capital: float = Field(default=10_000.0, gt=0.0, le=1e12)
    rebalancing_strategy: RebalancingStrategyLiteral = "buy_and_hold"
    benchmark: str = Field(default="SPY", min_length=1, max_length=15)
    max_points: int = Field(default=500, ge=20, le=5000)


class PortfolioCompareItemRequest(BaseModel):
    """Named allocation configuration included in a multi-portfolio comparison."""

    name: str = Field(..., min_length=1, max_length=60)
    allocations: list[PortfolioAllocationInput] = Field(..., min_length=1, max_length=25)


class PortfolioCompareRequest(BaseModel):
    """Request body for apples-to-apples comparison across multiple allocations."""

    portfolios: list[PortfolioCompareItemRequest] = Field(..., min_length=2, max_length=6)
    start_date: date | None = None
    end_date: date | None = None
    initial_capital: float = Field(default=10_000.0, gt=0.0, le=1e12)
    rebalancing_strategy: RebalancingStrategyLiteral = "buy_and_hold"
    benchmark: str = Field(default="SPY", min_length=1, max_length=15)
    max_points: int = Field(default=400, ge=20, le=3000)


class TickerCoverageItem(BaseModel):
    """Availability and overlap counts for one asset within the requested period."""

    ticker: str
    available: bool
    earliest_date: str | None = None
    latest_date: str | None = None
    rows_in_window: int
    missing_dates_in_union: int


class PortfolioValidationResponse(BaseModel):
    """Validation diagnostics for allocations, weights, trading calendar, and benchmark."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    tickers: list[str] = Field(default_factory=list)
    total_weight: float
    requested_start_date: str | None = None
    requested_end_date: str | None = None
    effective_start_date: str | None = None
    effective_end_date: str | None = None
    common_trading_days: int = 0
    union_trading_days: int = 0
    excluded_dates_count: int = 0
    excluded_dates_sample: list[str] = Field(default_factory=list)
    benchmark: str
    benchmark_available: bool = False
    ticker_coverage: list[TickerCoverageItem] = Field(default_factory=list)


class PortfolioPerformanceSummary(BaseModel):
    """Portfolio valuation and return metrics."""

    initial_value: float
    latest_value: float
    absolute_gain_loss: float
    cumulative_return: float
    cagr: float | None = None
    annualized_arithmetic_return: float | None = None
    annualized_volatility: float | None = None
    best_day_date: str | None = None
    best_day_return: float | None = None
    worst_day_date: str | None = None
    worst_day_return: float | None = None
    positive_day_pct: float | None = None
    max_drawdown: float | None = None
    max_drawdown_date: str | None = None
    max_recovery_days: int | None = None
    longest_drawdown_days: int = 0


class PortfolioRiskSummary(BaseModel):
    """Portfolio risk, efficiency, tail-risk, and risk-free basis metrics."""

    risk_free_source: str | None = None
    risk_free_coverage_pct: float
    sharpe_ratio: float | None = None
    sortino_ratio: float | None = None
    calmar_ratio: float | None = None
    treynor_ratio: float | None = None
    annualized_volatility: float | None = None
    downside_volatility: float | None = None
    upside_volatility: float | None = None
    var_90: float | None = None
    var_95: float | None = None
    var_99: float | None = None
    cvar_90: float | None = None
    cvar_95: float | None = None
    cvar_99: float | None = None
    worst_5d_return: float | None = None
    worst_20d_return: float | None = None
    max_drawdown: float | None = None
    average_drawdown: float | None = None
    pct_time_underwater: float | None = None
    current_vol_percentile: float | None = None


class PortfolioBenchmarkSummary(BaseModel):
    """Aligned benchmark metrics and CAPM-relative exposures."""

    benchmark: str
    available: bool
    latest_value: float | None = None
    cumulative_return: float | None = None
    cagr: float | None = None
    annualized_volatility: float | None = None
    max_drawdown: float | None = None
    relative_cumulative_return: float | None = None
    annualized_excess_return_vs_benchmark: float | None = None
    beta: float | None = None
    jensens_alpha: float | None = None
    correlation: float | None = None
    tracking_error: float | None = None
    information_ratio: float | None = None
    note: str = (
        "Benchmark comparison uses identical aligned trading dates and starting capital. "
        "SPY represents large-cap US equities and is not universally optimal for every allocation."
    )


class AssetAllocationBreakdownItem(BaseModel):
    """Asset-level target vs. current market weight, drift, and performance contribution."""

    ticker: str
    target_weight: float
    current_weight: float
    weight_drift: float
    initial_units: float
    latest_units: float
    initial_value: float
    latest_value: float
    asset_cumulative_return: float
    contribution_dollar: float
    contribution_return: float
    contribution_share_of_gain: float | None = None


class PortfolioSeriesPoint(BaseModel):
    """Single downsampled observation of portfolio valuation, benchmark, drawdown, and risk."""

    date: str
    portfolio_value: float
    benchmark_value: float | None = None
    portfolio_index: float
    benchmark_index: float | None = None
    drawdown: float
    rolling_vol_20d: float | None = None
    rolling_corr_60d: float | None = None


class PortfolioMethodologyMetadata(BaseModel):
    """Transparent specification of simulation assumptions and reconciliation accuracy."""

    price_basis: str = "adj_close_total_return_proxy"
    rebalancing_strategy: RebalancingStrategyLiteral
    rebalancing_convention: str
    rebalance_count: int
    rebalance_dates_sample: list[str] = Field(default_factory=list)
    total_turnover: float
    reconciliation_dollar_diff: float
    reconciliation_return_diff: float
    excludes_transaction_costs: bool = True
    excludes_taxes_and_slippage: bool = True
    disclaimer: str = PORTFOLIO_DISCLAIMER


class PortfolioAnalyzeResponse(BaseModel):
    """Complete portfolio backtest analytics, attribution, risk, and trajectory response."""

    portfolio_name: str
    initial_capital: float
    effective_start_date: str
    effective_end_date: str
    common_trading_days: int
    excluded_dates_count: int
    validation: PortfolioValidationResponse
    performance: PortfolioPerformanceSummary
    risk: PortfolioRiskSummary
    benchmark: PortfolioBenchmarkSummary
    allocations: list[AssetAllocationBreakdownItem]
    episodes: list[DrawdownEpisodeItem]
    series: list[PortfolioSeriesPoint]
    methodology: PortfolioMethodologyMetadata


class PortfolioComparisonItem(BaseModel):
    """Comparable summary and value series for one portfolio in a comparison run."""

    name: str
    allocations: list[AssetAllocationBreakdownItem]
    performance: PortfolioPerformanceSummary
    risk: PortfolioRiskSummary
    benchmark_relative_return: float | None = None
    value_series: list[dict[str, float | str | None]]


class PortfolioCompareResponse(BaseModel):
    """Uniform apples-to-apples multi-portfolio comparison response."""

    initial_capital: float
    rebalancing_strategy: RebalancingStrategyLiteral
    benchmark: str
    effective_start_date: str
    effective_end_date: str
    common_trading_days: int
    excluded_dates_count: int
    benchmark_summary: PortfolioBenchmarkSummary
    portfolios: list[PortfolioComparisonItem]
    disclaimer: str = PORTFOLIO_DISCLAIMER
