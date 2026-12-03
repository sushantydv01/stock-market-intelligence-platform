"""Causal return and dispersion features computed strictly from adjusted close."""

from __future__ import annotations

import pandas as pd


def compute_return_features(adj_close: pd.Series) -> pd.DataFrame:
    """Compute causal return features at date ``t`` using only prices at ``<= t``."""
    clean = adj_close.astype("float64").where(adj_close > 0.0)
    ret_1d = clean.pct_change(fill_method=None)

    return pd.DataFrame(
        {
            "ret_1d": ret_1d,
            "ret_lag_1": ret_1d.shift(1),
            "ret_lag_2": ret_1d.shift(2),
            "ret_5d": clean / clean.shift(5) - 1.0,
            "ret_10d": clean / clean.shift(10) - 1.0,
            "ret_20d": clean / clean.shift(20) - 1.0,
            "ret_60d": clean / clean.shift(60) - 1.0,
            "ret_mean_20d": ret_1d.rolling(window=20, min_periods=20).mean(),
            "ret_dispersion_20d": (
                ret_1d.rolling(window=20, min_periods=20).quantile(0.75)
                - ret_1d.rolling(window=20, min_periods=20).quantile(0.25)
            ),
        },
        index=adj_close.index,
    )
