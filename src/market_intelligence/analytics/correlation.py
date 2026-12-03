"""Return correlation, rolling correlation stability, and covariance analysis engine."""

from __future__ import annotations

import numpy as np
import pandas as pd

from market_intelligence.analytics.risk_free import TRADING_DAYS_PER_YEAR


def compute_return_correlation_matrices(
    returns_wide: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute Pearson and Spearman rank correlation matrices on aligned daily returns."""
    if returns_wide.empty:
        return pd.DataFrame(), pd.DataFrame()
    clean = returns_wide.dropna(how="any").astype("float64")
    if len(clean) < 2:
        cols = list(returns_wide.columns)
        empty = pd.DataFrame(np.nan, index=cols, columns=cols, dtype="float64")
        return empty, empty.copy()
    pearson = clean.corr(method="pearson")
    spearman = clean.corr(method="spearman")
    return pearson, spearman


def compute_covariance_matrices(
    returns_wide: pd.DataFrame,
    *,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute daily and annualized pairwise return covariance matrices."""
    if returns_wide.empty:
        return pd.DataFrame(), pd.DataFrame()
    clean = returns_wide.dropna(how="any").astype("float64")
    if len(clean) < 2:
        cols = list(returns_wide.columns)
        empty = pd.DataFrame(np.nan, index=cols, columns=cols, dtype="float64")
        return empty, empty.copy()
    daily_cov = clean.cov(ddof=1)
    annual_cov = daily_cov * float(trading_days)
    return daily_cov, annual_cov


def compute_rolling_pairwise_correlations(
    returns_wide: pd.DataFrame,
    *,
    windows: tuple[int, ...] = (20, 60, 120),
) -> pd.DataFrame:
    """Compute rolling pairwise Pearson correlations across specified trading-day windows."""
    if returns_wide.empty or returns_wide.shape[1] < 2:
        return pd.DataFrame()

    clean = returns_wide.dropna(how="any").astype("float64").sort_index()
    tickers = list(clean.columns)
    frames: dict[str, pd.Series] = {}

    for i, t1 in enumerate(tickers):
        for t2 in tickers[i + 1 :]:
            pair_label = f"{t1}_{t2}"
            for w in windows:
                col_name = f"corr_{pair_label}_{w}d"
                frames[col_name] = clean[t1].rolling(window=w, min_periods=w).corr(clean[t2])

    out = pd.DataFrame(frames, index=clean.index)
    out.index.name = "date"
    return out


def summarize_correlation_stability(rolling_corr_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize rolling correlation stability (mean, std, min, max, IQR) per pair/window."""
    cols = [
        "pair",
        "window_days",
        "observations",
        "mean",
        "std",
        "min",
        "p25",
        "median",
        "p75",
        "max",
        "iqr",
    ]
    if rolling_corr_df.empty:
        return pd.DataFrame(columns=cols)

    rows: list[dict[str, object]] = []
    for col in rolling_corr_df.columns:
        s = rolling_corr_df[col].dropna().astype("float64")
        # Expected format: corr_{T1}_{T2}_{W}d
        parts = col.split("_")
        pair = f"{parts[1]}-{parts[2]}" if len(parts) >= 4 else col
        win_str = parts[-1].rstrip("d")
        win_days = int(win_str) if win_str.isdigit() else 0
        if s.empty:
            continue
        p25 = float(s.quantile(0.25))
        p75 = float(s.quantile(0.75))
        rows.append(
            {
                "pair": pair,
                "window_days": win_days,
                "observations": int(len(s)),
                "mean": float(s.mean()),
                "std": float(s.std(ddof=1)) if len(s) >= 2 else float("nan"),
                "min": float(s.min()),
                "p25": p25,
                "median": float(s.median()),
                "p75": p75,
                "max": float(s.max()),
                "iqr": float(p75 - p25),
            }
        )
    return pd.DataFrame(rows, columns=cols)
