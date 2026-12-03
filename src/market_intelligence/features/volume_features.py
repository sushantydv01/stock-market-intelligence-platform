"""Causal volume and raw OHLCV price-action features."""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_volume_features(ohlcv_df: pd.DataFrame) -> pd.DataFrame:
    """Compute causal volume ratios, volatility, and |return|-volume correlation features."""
    vol = pd.to_numeric(ohlcv_df["volume"], errors="coerce").astype("float64")
    close = pd.to_numeric(ohlcv_df["close"], errors="coerce").astype("float64")
    high = pd.to_numeric(ohlcv_df["high"], errors="coerce").astype("float64")
    low = pd.to_numeric(ohlcv_df["low"], errors="coerce").astype("float64")

    vol_pct_change = vol.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan)
    vol_avg_20d = vol.rolling(window=20, min_periods=20).mean()
    vol_avg_60d = vol.rolling(window=60, min_periods=60).mean()

    vol_ratio_20d = vol / vol_avg_20d.where(vol_avg_20d > 0.0)
    rel_volume_60d = vol / vol_avg_60d.where(vol_avg_60d > 0.0)
    vol_vol_20d = vol_pct_change.rolling(window=20, min_periods=20).std(ddof=1)

    raw_ret = close.pct_change(fill_method=None)
    abs_raw_ret = raw_ret.abs()
    abs_ret_vol_corr_20d = abs_raw_ret.rolling(window=20, min_periods=20).corr(vol)
    intraday_range_pct = (high - low) / close.where(close > 0.0)

    return pd.DataFrame(
        {
            "volume_pct_change_1d": vol_pct_change,
            "volume_avg_20d": vol_avg_20d,
            "volume_ratio_20d": vol_ratio_20d,
            "relative_volume_60d": rel_volume_60d,
            "volume_volatility_20d": vol_vol_20d,
            "abs_ret_volume_corr_20d": abs_ret_vol_corr_20d,
            "intraday_range_pct": intraday_range_pct,
        },
        index=ohlcv_df.index,
    )
