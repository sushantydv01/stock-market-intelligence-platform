"""Risk-free rate conversion and strictly leakage-safe date alignment."""

from __future__ import annotations

import numpy as np
import pandas as pd

from market_intelligence.validation.market_data_validation import normalize_date_series

TRADING_DAYS_PER_YEAR = 252


def annualized_to_daily_rate(
    annualized_rate: pd.Series | float,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> pd.Series | float:
    """Convert annualized decimal yield to daily compounded rate: ``(1 + r)**(1/252) - 1``.

    Values ``<= -1.0`` or non-finite values are mapped to ``NaN`` rather than failing.
    """
    if trading_days <= 0:
        raise ValueError("trading_days must be positive.")

    if isinstance(annualized_rate, pd.Series):
        arr = pd.to_numeric(annualized_rate, errors="coerce").astype("float64")
        valid = np.isfinite(arr) & (arr > -1.0)
        out = pd.Series(np.nan, index=arr.index, dtype="float64")
        out.loc[valid] = np.power(1.0 + arr.loc[valid], 1.0 / trading_days) - 1.0
        return out

    val = float(annualized_rate)
    if not np.isfinite(val) or val <= -1.0:
        return float("nan")
    return float((1.0 + val) ** (1.0 / trading_days) - 1.0)


def align_risk_free_rates(
    target_dates: pd.Series,
    rf_df: pd.DataFrame,
    *,
    rate_col: str = "daily_rf_rate",
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> pd.Series:
    """Align risk-free rates to ``target_dates`` using backward-only (no-lookahead) matching.

    Uses ``pandas.merge_asof(..., direction="backward")`` so each trading date receives
    only the latest risk-free observation on or before that date. Never backfills from
    future Treasury observations; dates preceding the earliest Treasury observation receive
    ``NaN``.
    """
    if target_dates.empty:
        return pd.Series([], index=target_dates.index, dtype="float64")

    if rf_df.empty:
        return pd.Series(np.nan, index=target_dates.index, dtype="float64")

    if "date" not in rf_df.columns:
        raise ValueError("rf_df must contain a 'date' column.")

    left = pd.DataFrame(
        {
            "_orig_idx": target_dates.index,
            "_ts": pd.to_datetime(normalize_date_series(target_dates), errors="coerce"),
        }
    )
    valid_left = left.dropna(subset=["_ts"]).sort_values("_ts", kind="mergesort")

    right = rf_df.copy()
    right["_ts"] = pd.to_datetime(normalize_date_series(right["date"]), errors="coerce")
    if rate_col in right.columns:
        right["_rf"] = pd.to_numeric(right[rate_col], errors="coerce").astype("float64")
    elif "annualized_rate" in right.columns:
        right["_rf"] = annualized_to_daily_rate(
            right["annualized_rate"],
            trading_days=trading_days,
        )
    else:
        raise ValueError(f"rf_df must contain '{rate_col}' or 'annualized_rate'.")

    right = (
        right.dropna(subset=["_ts", "_rf"])
        .sort_values("_ts", kind="mergesort")
        .drop_duplicates(subset=["_ts"], keep="last")
    )

    if right.empty or valid_left.empty:
        return pd.Series(np.nan, index=target_dates.index, dtype="float64")

    merged = pd.merge_asof(
        valid_left,
        right[["_ts", "_rf"]],
        on="_ts",
        direction="backward",
        allow_exact_matches=True,
    )
    aligned = pd.Series(np.nan, index=target_dates.index, dtype="float64")
    aligned.loc[merged["_orig_idx"].values] = merged["_rf"].values
    return aligned
