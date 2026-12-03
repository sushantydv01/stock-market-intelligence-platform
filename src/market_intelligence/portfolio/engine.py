"""Hypothetical historical portfolio simulation engine (Buy & Hold + Rebalancing)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from market_intelligence.portfolio.validation import (
    DEFAULT_INITIAL_CAPITAL,
    PortfolioHoldingInput,
    RebalancingStrategy,
)


@dataclass(frozen=True)
class AssetAllocationSummary:
    """Initial vs. end-of-period holding, drift, and exact return/P&L contribution."""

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
    contribution_share_of_gain: float | None


@dataclass(frozen=True)
class PortfolioSimulationResult:
    """Exact time-series and reconciled attribution outputs for a portfolio run."""

    strategy: RebalancingStrategy
    initial_capital: float
    latest_value: float
    absolute_gain_loss: float
    cumulative_return: float
    value_series: pd.Series
    daily_returns: pd.Series
    weights_history: pd.DataFrame
    units_history: pd.DataFrame
    rebalance_dates: list[date]
    rebalance_count: int
    total_turnover: float
    allocations: list[AssetAllocationSummary]
    reconciliation_dollar_diff: float
    reconciliation_return_diff: float


def _period_key(d: date, strategy: RebalancingStrategy) -> tuple[int, ...]:
    if strategy == "monthly":
        return (d.year, d.month)
    if strategy == "quarterly":
        return (d.year, (d.month - 1) // 3 + 1)
    if strategy == "annual":
        return (d.year,)
    return (0,)


def simulate_portfolio(
    adj_close_wide: pd.DataFrame,
    holdings: list[PortfolioHoldingInput],
    *,
    initial_capital: float = DEFAULT_INITIAL_CAPITAL,
    strategy: RebalancingStrategy = "buy_and_hold",
) -> PortfolioSimulationResult:
    """Simulate a historical hypothetical long-only portfolio over aligned Adjusted Close prices.

    Methodology:
      - Uses Adjusted Close (total-return proxy including reinvested dividends and splits).
      - ``buy_and_hold``: Allocates ``initial_capital * target_weight`` at close of day 0,
        determines exact fractional units ``u_i = (w_i * V_0) / P_{i,0}``, and holds fixed
        units with natural weight drift throughout the evaluation period.
      - ``monthly`` / ``quarterly`` / ``annual``: Values holdings at end-of-day mark-to-market
        using pre-rebalance units, then resets units at closing Adjusted Close on the first
        trading day of each new calendar month/quarter/year (excluding commissions/taxes/slippage).
      - Attribution accumulates each asset's daily dollar gain
        ``u_{i,t-1} * (P_{i,t} - P_{i,t-1})`` across all sessions, guaranteeing
        exact reconciliation to ``V_T - V_0`` and cumulative return.
    """
    if len(adj_close_wide) < 2:
        raise ValueError("Portfolio simulation requires at least 2 aligned trading dates.")

    tickers = [h.ticker for h in holdings]
    target_weights = np.array([h.target_weight for h in holdings], dtype="float64")
    prices = adj_close_wide[tickers].to_numpy(dtype="float64")
    dates = list(adj_close_wide.index)
    n_days, n_assets = prices.shape

    if np.any(~np.isfinite(prices)) or np.any(prices <= 0.0):
        raise ValueError("Aligned price matrix contains non-positive or non-finite values.")

    units_hist = np.zeros((n_days, n_assets), dtype="float64")
    weights_hist = np.zeros((n_days, n_assets), dtype="float64")
    port_values = np.zeros(n_days, dtype="float64")
    dollar_contrib = np.zeros(n_assets, dtype="float64")

    # Day 0 initialization at closing Adjusted Close
    p0 = prices[0]
    current_units = (target_weights * initial_capital) / p0
    initial_units = current_units.copy()
    initial_asset_values = current_units * p0
    port_values[0] = float(initial_asset_values.sum())
    units_hist[0] = current_units
    weights_hist[0] = initial_asset_values / port_values[0]

    rebalance_dates: list[date] = []
    total_turnover = 0.0
    prev_period = _period_key(dates[0], strategy)

    for t in range(1, n_days):
        pt = prices[t]
        pt_prev = prices[t - 1]

        # Pre-rebalance mark-to-market valuation & daily dollar contribution attribution
        pre_asset_vals = current_units * pt
        dollar_contrib += current_units * (pt - pt_prev)
        vt = float(pre_asset_vals.sum())
        port_values[t] = vt

        cur_period = _period_key(dates[t], strategy)
        if strategy != "buy_and_hold" and cur_period != prev_period:
            target_asset_vals = target_weights * vt
            total_turnover += float(0.5 * np.abs(target_asset_vals - pre_asset_vals).sum() / vt)
            current_units = target_asset_vals / pt
            weights_hist[t] = target_weights
            rebalance_dates.append(dates[t])
        else:
            weights_hist[t] = pre_asset_vals / vt

        units_hist[t] = current_units
        prev_period = cur_period

    dt_index = pd.to_datetime(dates)
    value_series = pd.Series(port_values, index=dt_index, name="portfolio_value", dtype="float64")
    daily_returns = value_series.pct_change(fill_method=None).dropna()
    daily_returns.name = "portfolio_return"

    latest_value = float(port_values[-1])
    abs_gain = latest_value - float(initial_capital)
    cum_ret = latest_value / float(initial_capital) - 1.0

    latest_asset_vals = current_units * prices[-1]
    latest_weights = latest_asset_vals / latest_value

    allocations: list[AssetAllocationSummary] = []
    for i, h in enumerate(holdings):
        asset_cum = float(prices[-1, i] / prices[0, i] - 1.0)
        d_contrib = float(dollar_contrib[i])
        r_contrib = d_contrib / float(initial_capital)
        share_of_gain = float(d_contrib / abs_gain) if abs(abs_gain) > 1e-12 else None
        allocations.append(
            AssetAllocationSummary(
                ticker=h.ticker,
                target_weight=h.target_weight,
                current_weight=float(latest_weights[i]),
                weight_drift=float(latest_weights[i] - h.target_weight),
                initial_units=float(initial_units[i]),
                latest_units=float(current_units[i]),
                initial_value=float(initial_asset_values[i]),
                latest_value=float(latest_asset_vals[i]),
                asset_cumulative_return=asset_cum,
                contribution_dollar=d_contrib,
                contribution_return=r_contrib,
                contribution_share_of_gain=share_of_gain,
            )
        )

    reconcile_dollar = float(abs(dollar_contrib.sum() - abs_gain))
    reconcile_return = float(abs((dollar_contrib.sum() / initial_capital) - cum_ret))

    return PortfolioSimulationResult(
        strategy=strategy,
        initial_capital=float(initial_capital),
        latest_value=latest_value,
        absolute_gain_loss=abs_gain,
        cumulative_return=cum_ret,
        value_series=value_series,
        daily_returns=daily_returns,
        weights_history=pd.DataFrame(weights_hist, index=dt_index, columns=tickers),
        units_history=pd.DataFrame(units_hist, index=dt_index, columns=tickers),
        rebalance_dates=rebalance_dates,
        rebalance_count=len(rebalance_dates),
        total_turnover=float(total_turnover),
        allocations=allocations,
        reconciliation_dollar_diff=reconcile_dollar,
        reconciliation_return_diff=reconcile_return,
    )
