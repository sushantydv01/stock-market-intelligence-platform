"""Quantitative performance, risk, drawdown, and benchmark analysis for portfolios."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from market_intelligence.analytics.benchmark import (
    compute_benchmark_metrics,
    compute_rolling_benchmark_metrics,
)
from market_intelligence.analytics.efficiency import compute_efficiency_metrics
from market_intelligence.analytics.returns import compute_simple_returns, summarize_returns
from market_intelligence.analytics.risk import (
    compute_drawdown_series,
    compute_risk_metrics,
    compute_rolling_risk,
    extract_drawdown_episodes,
)
from market_intelligence.analytics.risk_free import align_risk_free_rates
from market_intelligence.portfolio.engine import PortfolioSimulationResult


@dataclass(frozen=True)
class PortfolioAnalyticsBundle:
    """Complete risk, efficiency, drawdown, rolling, and benchmark metrics for a portfolio."""

    simulation: PortfolioSimulationResult
    return_summary: dict[str, object]
    risk_summary: dict[str, object]
    efficiency_summary: dict[str, object]
    drawdown_df: pd.DataFrame
    drawdown_episodes_df: pd.DataFrame
    rolling_vol_20d: pd.Series
    risk_free_source: str | None
    risk_free_coverage_pct: float
    benchmark_ticker: str | None
    benchmark_available: bool
    benchmark_value_series: pd.Series
    benchmark_return_summary: dict[str, object] | None
    benchmark_risk_summary: dict[str, object] | None
    benchmark_relative: dict[str, object] | None
    rolling_benchmark_60d: pd.DataFrame


def analyze_portfolio_performance(
    simulation: PortfolioSimulationResult,
    *,
    rf_df: pd.DataFrame | None = None,
    benchmark_prices: pd.Series | None = None,
    benchmark_ticker: str | None = "SPY",
) -> PortfolioAnalyticsBundle:
    """Compute portfolio return, tail risk, efficiency ratios, and benchmark comparison.

    Reuses Milestone 3 quantitative engines cleanly and never silently substitutes 0.0
    when ``rf_df`` is empty or unavailable.
    """
    value_series = simulation.value_series
    port_rets = simulation.daily_returns

    ret_summary = summarize_returns(value_series)
    risk_summary = compute_risk_metrics(port_rets)
    dd_df = compute_drawdown_series(port_rets)
    episodes_df = extract_drawdown_episodes(dd_df)
    roll_risk_df = compute_rolling_risk(port_rets, window=20)
    rolling_vol_20d = roll_risk_df["rolling_vol_20d"]

    rf_daily: pd.Series | None = None
    rf_source: str | None = None
    if rf_df is not None and not rf_df.empty and not port_rets.empty:
        series_id = str(rf_df["series_id"].iloc[0]) if "series_id" in rf_df.columns else "DGS3MO"
        source = str(rf_df["source"].iloc[0]) if "source" in rf_df.columns else "FRED"
        rf_source = f"{source}:{series_id}"
        target_dates = pd.Series(port_rets.index, index=port_rets.index)
        rf_daily = align_risk_free_rates(target_dates, rf_df)

    bench_available = False
    bench_val_series = pd.Series(dtype="float64")
    bench_ret_sum: dict[str, object] | None = None
    bench_risk_sum: dict[str, object] | None = None
    bench_rel: dict[str, object] | None = None
    roll_bench_df = pd.DataFrame()
    beta_val = float("nan")
    ir_val = float("nan")

    if benchmark_prices is not None and not benchmark_prices.empty:
        aligned_bench = benchmark_prices.reindex(value_series.index).dropna()
        if len(aligned_bench) == len(value_series) and (aligned_bench > 0.0).all():
            bench_available = True
            bench_val_series = aligned_bench * (
                simulation.initial_capital / float(aligned_bench.iloc[0])
            )
            bench_rets = compute_simple_returns(aligned_bench)
            bench_ret_sum = summarize_returns(bench_val_series)
            bench_risk_sum = compute_risk_metrics(bench_rets)
            bench_rel = compute_benchmark_metrics(
                port_rets,
                bench_rets,
                rf_daily=rf_daily,
                is_benchmark=False,
            )
            beta_val = float(bench_rel.get("beta", float("nan")))
            ir_val = float(bench_rel.get("information_ratio", float("nan")))
            roll_bench_df = compute_rolling_benchmark_metrics(
                port_rets, bench_rets, window=60, rf_daily=rf_daily
            )

    eff_summary = compute_efficiency_metrics(
        value_series,
        port_rets,
        rf_daily=rf_daily,
        beta=beta_val,
        information_ratio=ir_val,
    )
    rf_coverage = float(eff_summary["rf_coverage_pct"])

    # Also compute annualized vol cleanly directly on port_rets if ret_summary lacked it
    if "annualized_volatility" not in ret_summary:
        ann_vol = (
            float(port_rets.std(ddof=1) * np.sqrt(252.0)) if len(port_rets) >= 2 else float("nan")
        )
        ret_summary = {**ret_summary, "annualized_volatility": ann_vol}

    return PortfolioAnalyticsBundle(
        simulation=simulation,
        return_summary=ret_summary,
        risk_summary=risk_summary,
        efficiency_summary=eff_summary,
        drawdown_df=dd_df,
        drawdown_episodes_df=episodes_df,
        rolling_vol_20d=rolling_vol_20d,
        risk_free_source=rf_source,
        risk_free_coverage_pct=rf_coverage,
        benchmark_ticker=benchmark_ticker,
        benchmark_available=bench_available,
        benchmark_value_series=bench_val_series,
        benchmark_return_summary=bench_ret_sum,
        benchmark_risk_summary=bench_risk_sum,
        benchmark_relative=bench_rel,
        rolling_benchmark_60d=roll_bench_df,
    )
