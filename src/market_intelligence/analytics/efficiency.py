"""Risk-return efficiency metrics (Sharpe, Sortino, Calmar, Treynor, Return/Drawdown)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from market_intelligence.analytics.returns import summarize_returns
from market_intelligence.analytics.risk import compute_downside_volatility, compute_risk_metrics
from market_intelligence.analytics.risk_free import TRADING_DAYS_PER_YEAR


def compute_efficiency_metrics(
    prices: pd.Series,
    returns: pd.Series,
    *,
    rf_daily: pd.Series | None = None,
    beta: float = float("nan"),
    information_ratio: float = float("nan"),
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> dict[str, object]:
    """Compute risk-adjusted performance ratios with strict zero-denominator guards."""
    ret_summary = summarize_returns(prices, trading_days=trading_days)
    risk_summary = compute_risk_metrics(returns, trading_days=trading_days)

    cagr = float(ret_summary["cagr"])
    cum_ret = float(ret_summary["cumulative_total_return"])
    ann_vol = float(risk_summary["annualized_volatility"])
    max_dd = float(risk_summary["max_drawdown"])

    clean_rets = returns.dropna().astype("float64")
    if rf_daily is not None:
        aligned_rf = rf_daily.reindex(clean_rets.index).astype("float64")
        valid_mask = clean_rets.notna() & aligned_rf.notna()
        excess = clean_rets.loc[valid_mask] - aligned_rf.loc[valid_mask]
        rf_coverage_pct = float(valid_mask.mean()) if not clean_rets.empty else 0.0
    else:
        # Never silently substitute 0.0 when no risk-free rate series is supplied.
        excess = pd.Series(dtype="float64")
        rf_coverage_pct = 0.0

    if len(excess) >= 2:
        ann_excess_mean = float(excess.mean() * trading_days)
        excess_std = float(excess.std(ddof=1) * np.sqrt(trading_days))
        sharpe = (
            float(ann_excess_mean / excess_std)
            if np.isfinite(excess_std) and excess_std > 1e-16
            else float("nan")
        )
        excess_downside = compute_downside_volatility(excess, mar=0.0, trading_days=trading_days)
        sortino = (
            float(ann_excess_mean / excess_downside)
            if np.isfinite(excess_downside) and excess_downside > 1e-16
            else float("nan")
        )
        treynor = (
            float(ann_excess_mean / beta)
            if np.isfinite(beta) and abs(beta) > 1e-12
            else float("nan")
        )
    else:
        ann_excess_mean = float("nan")
        sharpe = float("nan")
        sortino = float("nan")
        treynor = float("nan")

    calmar = (
        float(cagr / abs(max_dd))
        if np.isfinite(cagr) and np.isfinite(max_dd) and abs(max_dd) > 1e-16
        else float("nan")
    )
    return_to_dd = (
        float(cum_ret / abs(max_dd))
        if np.isfinite(cum_ret) and np.isfinite(max_dd) and abs(max_dd) > 1e-16
        else float("nan")
    )

    return {
        "cagr": cagr,
        "cumulative_total_return": cum_ret,
        "annualized_volatility": ann_vol,
        "annualized_excess_return_over_rf": ann_excess_mean,
        "rf_coverage_pct": rf_coverage_pct,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "calmar_ratio": calmar,
        "information_ratio": float(information_ratio),
        "treynor_ratio": treynor,
        "max_drawdown": max_dd,
        "return_to_drawdown": return_to_dd,
    }
