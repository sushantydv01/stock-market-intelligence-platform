"""Pydantic schemas for Milestone 3 quantitative analytics endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PerformanceMetricsResponse(BaseModel):
    """Return and consistency summary computed from Adjusted Close."""

    ticker: str
    price_basis: str = "adj_close"
    start_date: str
    end_date: str
    trading_days: int
    return_observations: int
    cumulative_total_return: float | None = None
    cagr: float | None = None
    annualized_volatility: float | None = None
    mean_daily_return: float | None = None
    median_daily_return: float | None = None
    annualized_arithmetic_return: float | None = None
    geometric_mean_daily_return: float | None = None
    ytd_return: float | None = None
    best_day_date: str | None = None
    best_day_return: float | None = None
    worst_day_date: str | None = None
    worst_day_return: float | None = None
    positive_day_pct: float | None = None
    average_gain: float | None = None
    average_loss: float | None = None
    gain_loss_ratio: float | None = None
    period_returns: dict[str, float | None] = Field(
        default_factory=dict,
        description="Selected trailing horizon returns (1m=21d, 3m=63d, 6m=126d, 12m=252d).",
    )


class RiskMetricsResponse(BaseModel):
    """Risk, efficiency ratios, tail risk, and drawdown summary."""

    ticker: str
    price_basis: str = "adj_close"
    risk_free_source: str | None = None
    risk_free_coverage_pct: float
    start_date: str
    end_date: str
    sharpe_ratio: float | None = None
    sortino_ratio: float | None = None
    calmar_ratio: float | None = None
    annualized_volatility: float | None = None
    downside_volatility: float | None = None
    upside_volatility: float | None = None
    max_drawdown: float | None = None
    max_drawdown_date: str | None = None
    average_drawdown: float | None = None
    average_underwater_drawdown: float | None = None
    longest_drawdown_days: int
    max_recovery_days: int | None = None
    pct_time_underwater: float | None = None
    var_90: float | None = None
    var_95: float | None = None
    var_99: float | None = None
    cvar_90: float | None = None
    cvar_95: float | None = None
    cvar_99: float | None = None
    worst_5d_return: float | None = None
    worst_20d_return: float | None = None
    current_vol_percentile: float | None = None


class BenchmarkMetricsResponse(BaseModel):
    """Benchmark-relative CAPM and conditional exposure metrics."""

    ticker: str
    benchmark: str
    risk_free_source: str | None = None
    start_date: str
    end_date: str
    aligned_observations: int
    beta: float | None = None
    jensens_alpha: float | None = None
    correlation: float | None = None
    tracking_error: float | None = None
    information_ratio: float | None = None
    relative_cumulative_return: float | None = None
    annualized_excess_return_vs_benchmark: float | None = None
    downside_beta: float | None = None
    upside_beta: float | None = None
    downside_correlation: float | None = None
    upside_correlation: float | None = None


class RollingCorrelationPoint(BaseModel):
    """Single rolling correlation observation."""

    date: str
    values: dict[str, float | None]


class CorrelationMatrixResponse(BaseModel):
    """Pearson & Spearman daily return correlation matrices (never nominal prices)."""

    tickers: list[str]
    return_basis: str = "adj_close_daily_returns"
    start_date: str
    end_date: str
    aligned_observations: int
    pearson: dict[str, dict[str, float | None]]
    spearman: dict[str, dict[str, float | None]]
    rolling_window_days: int | None = None
    rolling_series: list[RollingCorrelationPoint] | None = None
    note: str = (
        "Correlations are computed on aligned daily Adjusted Close returns. "
        "Three instruments are insufficient for broad diversification conclusions."
    )


class DrawdownPoint(BaseModel):
    """Single observation in a drawdown series."""

    date: str
    drawdown: float
    wealth_index: float
    is_underwater: bool
    drawdown_duration_days: int


class DrawdownEpisodeItem(BaseModel):
    """Distinct peak-to-trough-to-recovery drawdown episode."""

    episode_id: int
    peak_date: str
    trough_date: str
    recovery_date: str | None = None
    max_drawdown: float
    peak_to_trough_days: int
    recovery_days: int | None = None
    total_duration_days: int
    recovered: bool


class DrawdownResponse(BaseModel):
    """Drawdown summary, episodes, and downsampled curve for visualization."""

    ticker: str
    start_date: str
    end_date: str
    total_observations: int
    returned_points: int
    max_drawdown: float | None = None
    max_drawdown_date: str | None = None
    average_drawdown: float | None = None
    longest_drawdown_days: int
    max_recovery_days: int | None = None
    pct_time_underwater: float | None = None
    episodes: list[DrawdownEpisodeItem]
    series: list[DrawdownPoint]
