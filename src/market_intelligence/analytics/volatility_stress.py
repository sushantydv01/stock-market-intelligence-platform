"""Historical volatility behavior, stress episodes, and raw OHLCV price-action analysis."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from market_intelligence.analytics.risk import (
    compute_drawdown_series,
    extract_drawdown_episodes,
)
from market_intelligence.analytics.risk_free import TRADING_DAYS_PER_YEAR
from market_intelligence.validation.market_data_validation import normalize_date_series


def analyze_volatility_behavior(
    returns: pd.Series,
    *,
    windows: tuple[int, ...] = (20, 60, 120),
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Compute multi-window rolling volatility, clustering diagnostics, and high/low regimes."""
    clean = returns.dropna().astype("float64").sort_index()
    roll_df = pd.DataFrame(index=clean.index)
    scale = np.sqrt(trading_days)

    for w in windows:
        roll_df[f"rolling_vol_{w}d"] = clean.rolling(window=w, min_periods=w).std(ddof=1) * scale

    vol20 = roll_df.get("rolling_vol_20d", pd.Series(dtype="float64")).dropna()
    if len(clean) > 10 and float(clean.std(ddof=1)) > 1e-16:
        abs_ac1 = float(clean.abs().autocorr(lag=1))
        sq_ac1 = float((clean**2).autocorr(lag=1))
        sq_ac5 = float((clean**2).autocorr(lag=5))
    else:
        abs_ac1 = float("nan")
        sq_ac1 = float("nan")
        sq_ac5 = float("nan")

    if not vol20.empty:
        p90 = float(vol20.quantile(0.90))
        p10 = float(vol20.quantile(0.10))
        vol_diff = vol20.diff().dropna()
        spike_thresh = float(vol_diff.quantile(0.95)) if not vol_diff.empty else float("nan")
        spike_count = int((vol_diff > spike_thresh).sum()) if np.isfinite(spike_thresh) else 0
        summary = {
            "vol_20d_mean": float(vol20.mean()),
            "vol_20d_median": float(vol20.median()),
            "vol_20d_min": float(vol20.min()),
            "vol_20d_min_date": vol20.idxmin().date(),
            "vol_20d_max": float(vol20.max()),
            "vol_20d_max_date": vol20.idxmax().date(),
            "vol_20d_p10_threshold": p10,
            "vol_20d_p90_threshold": p90,
            "high_vol_days_count": int((vol20 >= p90).sum()),
            "low_vol_days_count": int((vol20 <= p10).sum()),
            "vol_spike_days_count": spike_count,
            "abs_return_autocorr_lag1": abs_ac1,
            "sq_return_autocorr_lag1": sq_ac1,
            "sq_return_autocorr_lag5": sq_ac5,
        }
    else:
        summary = {
            "vol_20d_mean": float("nan"),
            "vol_20d_median": float("nan"),
            "vol_20d_min": float("nan"),
            "vol_20d_min_date": None,
            "vol_20d_max": float("nan"),
            "vol_20d_max_date": None,
            "vol_20d_p10_threshold": float("nan"),
            "vol_20d_p90_threshold": float("nan"),
            "high_vol_days_count": 0,
            "low_vol_days_count": 0,
            "vol_spike_days_count": 0,
            "abs_return_autocorr_lag1": abs_ac1,
            "sq_return_autocorr_lag1": sq_ac1,
            "sq_return_autocorr_lag5": sq_ac5,
        }

    return roll_df, summary


def identify_stress_periods(
    returns: pd.Series,
    *,
    top_n: int = 5,
) -> pd.DataFrame:
    """Identify the deepest observed historical drawdown stress episodes without event guessing."""
    cols = [
        "episode_id",
        "start_date",
        "trough_date",
        "end_date",
        "cumulative_return_peak_to_trough",
        "max_drawdown",
        "peak_to_trough_days",
        "recovery_days",
        "total_duration_days",
        "recovered",
    ]
    dd_df = compute_drawdown_series(returns)
    episodes = extract_drawdown_episodes(dd_df)
    if episodes.empty:
        return pd.DataFrame(columns=cols)

    top = episodes.sort_values("max_drawdown", ascending=True).head(top_n).copy()
    last_observed_date = dd_df["date"].iloc[-1]
    top["start_date"] = top["peak_date"]
    top["end_date"] = top["recovery_date"].where(top["recovered"], last_observed_date)
    top["cumulative_return_peak_to_trough"] = top["max_drawdown"]
    return top[cols].reset_index(drop=True)


def compute_volume_and_price_action(
    ohlcv_df: pd.DataFrame,
    *,
    ticker: str | None = None,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Compute raw OHLCV volume and intraday/gap price-action metrics.

    Strictly separated from ``adj_close`` total-return analytics. Correlation with volume
    is purely descriptive and must not be interpreted as causal.
    """
    cols = [
        "date",
        "ticker",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "rolling_20d_avg_volume",
        "volume_ratio_20d",
        "volume_pct_change",
        "high_low_pct_range",
        "open_to_close_return",
        "overnight_gap_return",
        "raw_close_return",
    ]
    if ohlcv_df.empty:
        return pd.DataFrame(columns=cols), {}

    work = ohlcv_df.copy()
    if ticker is not None and "ticker" in work.columns:
        work = work[work["ticker"] == ticker].copy()
    if work.empty:
        return pd.DataFrame(columns=cols), {}

    work["date"] = normalize_date_series(work["date"])
    work = work.sort_values("date", kind="mergesort").reset_index(drop=True)
    for c in ("open", "high", "low", "close", "volume"):
        work[c] = pd.to_numeric(work[c], errors="coerce").astype("float64")

    work["rolling_20d_avg_volume"] = work["volume"].rolling(window=20, min_periods=20).mean()
    work["volume_ratio_20d"] = work["volume"] / work["rolling_20d_avg_volume"].where(
        work["rolling_20d_avg_volume"] > 0.0
    )
    work["volume_pct_change"] = work["volume"].pct_change(fill_method=None)
    work["high_low_pct_range"] = (work["high"] - work["low"]) / work["close"].where(
        work["close"] > 0.0
    )
    work["open_to_close_return"] = (work["close"] - work["open"]) / work["open"].where(
        work["open"] > 0.0
    )
    prev_close = work["close"].shift(1)
    work["overnight_gap_return"] = (work["open"] - prev_close) / prev_close.where(prev_close > 0.0)
    work["raw_close_return"] = work["close"].pct_change(fill_method=None)

    valid_ret_vol = work[["raw_close_return", "volume"]].replace([np.inf, -np.inf], np.nan).dropna()
    if len(valid_ret_vol) >= 5 and float(valid_ret_vol["volume"].std(ddof=1)) > 0.0:
        ret_std = float(valid_ret_vol["raw_close_return"].std(ddof=1))
        abs_std = float(valid_ret_vol["raw_close_return"].abs().std(ddof=1))
        corr_ret_vol = (
            float(valid_ret_vol["raw_close_return"].corr(valid_ret_vol["volume"]))
            if ret_std > 1e-16
            else float("nan")
        )
        corr_abs_vol = (
            float(valid_ret_vol["raw_close_return"].abs().corr(valid_ret_vol["volume"]))
            if abs_std > 1e-16
            else float("nan")
        )
        spearman_abs_vol = (
            float(
                stats.spearmanr(
                    valid_ret_vol["raw_close_return"].abs(),
                    valid_ret_vol["volume"],
                ).statistic
            )
            if abs_std > 1e-16
            else float("nan")
        )
    else:
        corr_ret_vol = float("nan")
        corr_abs_vol = float("nan")
        spearman_abs_vol = float("nan")

    summary = {
        "observations": int(len(work)),
        "avg_volume": float(work["volume"].mean()),
        "median_volume": float(work["volume"].median()),
        "max_volume": float(work["volume"].max()),
        "avg_high_low_pct_range": float(work["high_low_pct_range"].mean()),
        "avg_open_to_close_return": float(work["open_to_close_return"].mean()),
        "avg_overnight_gap_return": float(work["overnight_gap_return"].mean()),
        "pearson_corr_return_volume": corr_ret_vol,
        "pearson_corr_abs_return_volume": corr_abs_vol,
        "spearman_corr_abs_return_volume": spearman_abs_vol,
    }

    return work[cols], summary
