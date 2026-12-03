"""Causal rolling volatility, downside volatility, and relative volatility features."""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def compute_volatility_features(adj_close: pd.Series) -> pd.DataFrame:
    """Compute trailing volatility features at ``t`` using only returns at ``<= t``."""
    clean = adj_close.astype("float64").where(adj_close > 0.0)
    ret_1d = clean.pct_change(fill_method=None)
    scale = np.sqrt(TRADING_DAYS_PER_YEAR)

    vol_5d = ret_1d.rolling(window=5, min_periods=5).std(ddof=1) * scale
    vol_10d = ret_1d.rolling(window=10, min_periods=10).std(ddof=1) * scale
    vol_20d = ret_1d.rolling(window=20, min_periods=20).std(ddof=1) * scale
    vol_60d = ret_1d.rolling(window=60, min_periods=60).std(ddof=1) * scale

    down_sq = np.minimum(ret_1d, 0.0) ** 2
    downside_vol_20d = np.sqrt(down_sq.rolling(window=20, min_periods=20).mean()) * scale

    vol_change_5d = vol_20d - vol_20d.shift(5)
    vol_ratio_20_60 = vol_20d / vol_60d.where(vol_60d > 1e-12)
    # Trailing 252-day percentile rank avoids any future-window leakage.
    vol_percentile_252d = vol_20d.rolling(window=252, min_periods=20).rank(pct=True)

    return pd.DataFrame(
        {
            "vol_5d": vol_5d,
            "vol_10d": vol_10d,
            "vol_20d": vol_20d,
            "vol_60d": vol_60d,
            "downside_vol_20d": downside_vol_20d,
            "vol_change_5d": vol_change_5d,
            "vol_ratio_20_60": vol_ratio_20_60,
            "vol_percentile_252d": vol_percentile_252d,
        },
        index=adj_close.index,
    )
