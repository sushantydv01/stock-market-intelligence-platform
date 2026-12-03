"""Interpretable causal anomaly detection using trailing rolling robust z-scores."""

from __future__ import annotations

import numpy as np
import pandas as pd

from market_intelligence.validation.market_data_validation import normalize_date_series

ANOMALY_COLUMNS: tuple[str, ...] = (
    "ticker",
    "date",
    "anomaly_type",
    "observed_metric",
    "historical_comparison",
    "severity_score",
    "explanation",
)

MAD_SCALE = 1.4826  # Consistency constant for normal-equivalent MAD scale.


def _rolling_robust_z(
    series: pd.Series,
    *,
    window: int = 60,
    min_periods: int = 20,
) -> tuple[pd.Series, pd.Series]:
    """Compute strictly causal trailing robust z-score ``(x_t - med_{t-1}) / (1.4826 * mad)``."""
    prior = series.shift(1)
    med = prior.rolling(window=window, min_periods=min_periods).median()
    mad = (prior - med).abs().rolling(window=window, min_periods=min_periods).median()
    scale = MAD_SCALE * mad
    z = (series - med) / scale.where(scale > 1e-12)
    return z, med


def detect_market_anomalies(
    prices_df: pd.DataFrame,
    *,
    window: int = 60,
    min_periods: int = 20,
    z_threshold: float = 3.5,
) -> pd.DataFrame:
    """Identify unusual return, volatility, volume, and price-range observations causally.

    All baselines are computed exclusively over ``[t - window, t - 1]`` prior sessions.
    """
    if prices_df.empty:
        return pd.DataFrame(columns=list(ANOMALY_COLUMNS))

    work = prices_df.copy()
    work["date"] = normalize_date_series(work["date"])
    work = work.sort_values(["ticker", "date"], kind="mergesort").reset_index(drop=True)

    rows: list[dict[str, object]] = []
    for ticker, grp in work.groupby("ticker", sort=True):
        g = grp.sort_values("date", kind="mergesort").reset_index(drop=True)
        adj = pd.to_numeric(g["adj_close"], errors="coerce").astype("float64")
        high = pd.to_numeric(g["high"], errors="coerce").astype("float64")
        low = pd.to_numeric(g["low"], errors="coerce").astype("float64")
        close = pd.to_numeric(g["close"], errors="coerce").astype("float64")
        vol = pd.to_numeric(g["volume"], errors="coerce").astype("float64")

        ret_1d = adj.pct_change(fill_method=None)
        vol_20d = ret_1d.rolling(window=20, min_periods=20).std(ddof=1) * np.sqrt(252.0)
        vol_20d_change = vol_20d.diff()
        range_pct = (high - low) / close.where(close > 0.0)

        z_ret, med_ret = _rolling_robust_z(ret_1d, window=window, min_periods=min_periods)
        z_vspike, med_vchg = _rolling_robust_z(
            vol_20d_change,
            window=window,
            min_periods=min_periods,
        )
        z_vol, med_vol = _rolling_robust_z(vol, window=window, min_periods=min_periods)
        z_rng, med_rng = _rolling_robust_z(range_pct, window=window, min_periods=min_periods)

        for idx in g.index:
            d = g.loc[idx, "date"]

            # 1. Return outlier (two-sided)
            zr = z_ret.iloc[idx]
            if pd.notna(zr) and abs(zr) >= z_threshold:
                obs = float(ret_1d.iloc[idx])
                base = float(med_ret.iloc[idx])
                rows.append(
                    {
                        "ticker": str(ticker),
                        "date": d,
                        "anomaly_type": "return_outlier",
                        "observed_metric": obs,
                        "historical_comparison": base,
                        "severity_score": float(abs(zr)),
                        "explanation": (
                            f"Daily adjusted return {obs * 100:.2f}% deviated {abs(zr):.2f} "
                            f"robust MAD-sigmas from prior {window}d median ({base * 100:.2f}%)."
                        ),
                    }
                )

            # 2. Volatility spike (upper-tail jump in 20d rolling annualized volatility)
            zv = z_vspike.iloc[idx]
            if pd.notna(zv) and zv >= z_threshold:
                obs_chg = float(vol_20d_change.iloc[idx])
                base_chg = float(med_vchg.iloc[idx])
                rows.append(
                    {
                        "ticker": str(ticker),
                        "date": d,
                        "anomaly_type": "volatility_spike",
                        "observed_metric": float(vol_20d.iloc[idx]),
                        "historical_comparison": float(vol_20d.iloc[idx] - obs_chg + base_chg),
                        "severity_score": float(zv),
                        "explanation": (
                            f"20d annualized volatility jumped by {obs_chg * 100:.2f} pp "
                            f"(robust z={zv:.2f} vs prior {window}d median change)."
                        ),
                    }
                )

            # 3. Volume spike (upper-tail)
            zvol = z_vol.iloc[idx]
            if pd.notna(zvol) and zvol >= z_threshold:
                obs_vol = float(vol.iloc[idx])
                base_vol = float(med_vol.iloc[idx])
                ratio = obs_vol / base_vol if base_vol > 0 else float("nan")
                rows.append(
                    {
                        "ticker": str(ticker),
                        "date": d,
                        "anomaly_type": "volume_spike",
                        "observed_metric": obs_vol,
                        "historical_comparison": base_vol,
                        "severity_score": float(zvol),
                        "explanation": (
                            f"Trading volume ({obs_vol / 1e6:.2f}M) was {ratio:.2f}x prior "
                            f"{window}d median ({base_vol / 1e6:.2f}M, robust z={zvol:.2f})."
                        ),
                    }
                )

            # 4. Intraday price-range outlier (upper-tail)
            zrng = z_rng.iloc[idx]
            if pd.notna(zrng) and zrng >= z_threshold:
                obs_rng = float(range_pct.iloc[idx])
                base_rng = float(med_rng.iloc[idx])
                rows.append(
                    {
                        "ticker": str(ticker),
                        "date": d,
                        "anomaly_type": "price_range_outlier",
                        "observed_metric": obs_rng,
                        "historical_comparison": base_rng,
                        "severity_score": float(zrng),
                        "explanation": (
                            f"Intraday (H-L)/C range {obs_rng * 100:.2f}% exceeded prior "
                            f"{window}d median ({base_rng * 100:.2f}%, robust z={zrng:.2f})."
                        ),
                    }
                )

    if not rows:
        return pd.DataFrame(columns=list(ANOMALY_COLUMNS))

    return (
        pd.DataFrame(rows, columns=list(ANOMALY_COLUMNS))
        .sort_values(["ticker", "date", "anomaly_type"], kind="mergesort")
        .reset_index(drop=True)
    )
