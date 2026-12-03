"""Portfolio allocation, trading calendar, and price coverage validation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Literal

import pandas as pd

from market_intelligence.validation.market_data_validation import (
    normalize_date_series,
    normalize_ticker_symbol,
)

RebalancingStrategy = Literal["buy_and_hold", "monthly", "quarterly", "annual"]
VALID_REBALANCING_STRATEGIES: tuple[RebalancingStrategy, ...] = (
    "buy_and_hold",
    "monthly",
    "quarterly",
    "annual",
)
WEIGHT_SUM_TOLERANCE: float = 1e-4
DEFAULT_INITIAL_CAPITAL: float = 10_000.0
MAX_PORTFOLIO_HOLDINGS: int = 25


@dataclass(frozen=True)
class PortfolioHoldingInput:
    """Validated target holding weight for a single instrument."""

    ticker: str
    target_weight: float


@dataclass(frozen=True)
class TickerCoverageStats:
    """Data coverage diagnostics for one portfolio constituent or benchmark."""

    ticker: str
    available: bool
    earliest_date: date | None
    latest_date: date | None
    rows_in_window: int
    missing_dates_in_union: int


@dataclass(frozen=True)
class AlignedPricePanel:
    """Strictly aligned Adjusted Close price matrix with excluded-date tracking."""

    adj_close_wide: pd.DataFrame
    requested_start_date: date | None
    requested_end_date: date | None
    effective_start_date: date
    effective_end_date: date
    common_trading_days: int
    union_trading_days: int
    excluded_dates: list[date]
    ticker_coverage: list[TickerCoverageStats]


def validate_portfolio_inputs(
    holdings: list[tuple[str, float]],
    *,
    initial_capital: float = DEFAULT_INITIAL_CAPITAL,
    strategy: str = "buy_and_hold",
    start_date: date | None = None,
    end_date: date | None = None,
    benchmark: str = "SPY",
) -> tuple[list[PortfolioHoldingInput], RebalancingStrategy, str]:
    """Validate portfolio constituents, long-only weights, capital, strategy, and dates.

    Rejects empty portfolios, duplicate tickers, negative or >100% weights, weights whose
    sum deviates from 1.0 by more than ``WEIGHT_SUM_TOLERANCE`` (never silently
    normalizing), non-positive initial capital, invalid strategies, and reversed dates.
    """
    if not holdings:
        raise ValueError("Portfolio must include at least one asset allocation.")
    if len(holdings) > MAX_PORTFOLIO_HOLDINGS:
        raise ValueError(f"Portfolio cannot exceed {MAX_PORTFOLIO_HOLDINGS} holdings.")

    if not math.isfinite(initial_capital) or initial_capital <= 0.0:
        raise ValueError("Initial hypothetical capital must be a finite number greater than 0.")
    if initial_capital > 1e12:
        raise ValueError("Initial hypothetical capital cannot exceed $1,000,000,000,000.")

    if strategy not in VALID_REBALANCING_STRATEGIES:
        allowed = ", ".join(VALID_REBALANCING_STRATEGIES)
        raise ValueError(f"Unsupported rebalancing strategy '{strategy}'. Allowed: {allowed}.")
    typed_strategy: RebalancingStrategy = strategy  # type: ignore[assignment]

    if start_date is not None and end_date is not None and start_date > end_date:
        raise ValueError(
            f"Invalid date range: start_date ({start_date}) must be <= end_date ({end_date})."
        )

    norm_benchmark = normalize_ticker_symbol(benchmark)

    seen: set[str] = set()
    validated: list[PortfolioHoldingInput] = []
    total_weight = 0.0

    for raw_ticker, raw_weight in holdings:
        ticker = normalize_ticker_symbol(raw_ticker)
        if ticker in seen:
            raise ValueError(f"Duplicate ticker '{ticker}' in portfolio allocations.")
        seen.add(ticker)

        if not math.isfinite(raw_weight):
            raise ValueError(f"Weight for '{ticker}' must be a finite number.")
        if raw_weight < 0.0 or raw_weight > 1.0:
            raise ValueError(
                f"Weight for '{ticker}' ({raw_weight:.6f}) must be between 0.0 and 1.0 "
                "(0% to 100%, long-only)."
            )
        total_weight += float(raw_weight)
        validated.append(PortfolioHoldingInput(ticker=ticker, target_weight=float(raw_weight)))

    if abs(total_weight - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError(
            f"Allocation weights must sum to 100.00% (got {total_weight * 100.0:.2f}%, "
            f"tolerance ±{WEIGHT_SUM_TOLERANCE * 100.0:.2f}%). Weights are not auto-normalized."
        )

    # Filter zero-weight holdings out only after validation or keep them explicitly? Keep them!
    return validated, typed_strategy, norm_benchmark


def align_portfolio_price_matrix(
    prices_df: pd.DataFrame,
    tickers: list[str],
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    min_common_days: int = 2,
) -> AlignedPricePanel:
    """Align Adjusted Close prices on common valid trading dates without inventing values."""
    if prices_df.empty:
        raise ValueError("No curated market price records available for the selected assets.")

    work = prices_df.copy()
    work["date"] = normalize_date_series(work["date"])
    work["ticker"] = work["ticker"].astype(str).str.strip().str.upper()
    work["adj_close"] = pd.to_numeric(work["adj_close"], errors="coerce").astype("float64")

    if start_date is not None:
        work = work[work["date"] >= start_date]
    if end_date is not None:
        work = work[work["date"] <= end_date]

    work = work[work["ticker"].isin(tickers)]

    # Build wide Adjusted Close matrix without forward-filling missing dates
    wide = (
        work.pivot_table(index="date", columns="ticker", values="adj_close", aggfunc="last")
        .sort_index()
        .reindex(columns=tickers)
    )
    # Treat non-positive adjusted close as invalid/missing
    wide = wide.where(wide > 0.0)

    union_dates = list(wide.index)
    coverage: list[TickerCoverageStats] = []
    for t in tickers:
        col = wide[t].dropna() if t in wide.columns else pd.Series(dtype="float64")
        coverage.append(
            TickerCoverageStats(
                ticker=t,
                available=not col.empty,
                earliest_date=col.index[0] if not col.empty else None,
                latest_date=col.index[-1] if not col.empty else None,
                rows_in_window=int(len(col)),
                missing_dates_in_union=int(len(union_dates) - len(col)),
            )
        )

    missing_tickers = [c.ticker for c in coverage if c.rows_in_window == 0]
    if missing_tickers:
        raise ValueError(
            "Insufficient price data in the selected period for ticker(s): "
            f"{', '.join(missing_tickers)}."
        )

    common = wide.dropna(how="any").sort_index()
    excluded = [d for d in union_dates if d not in set(common.index)]

    if len(common) < min_common_days:
        raise ValueError(
            f"Only {len(common)} common trading session(s) exist across "
            f"{', '.join(tickers)} in the requested period; at least {min_common_days} "
            "overlapping trading days are required."
        )

    return AlignedPricePanel(
        adj_close_wide=common,
        requested_start_date=start_date,
        requested_end_date=end_date,
        effective_start_date=common.index[0],
        effective_end_date=common.index[-1],
        common_trading_days=int(len(common)),
        union_trading_days=int(len(union_dates)),
        excluded_dates=excluded,
        ticker_coverage=coverage,
    )
