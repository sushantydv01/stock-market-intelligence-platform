"""Causal technical, momentum, RSI, drawdown, and range features on adjusted close."""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_wilder_rsi(adj_close: pd.Series, window: int = 14) -> pd.Series:
    """Compute causal Wilder's RSI (``alpha = 1 / window``) bounded in ``[0, 100]``.

    Returns ``NaN`` until ``window`` return changes are observed; handles zero-loss
    intervals cleanly (RSI=100 when avg_gain > 0 and avg_loss == 0; RSI=50 if both 0).
    """
    clean = adj_close.astype("float64").where(adj_close > 0.0)
    delta = clean.diff()
    gains = delta.clip(lower=0.0)
    losses = (-delta).clip(lower=0.0)

    avg_gain = gains.ewm(alpha=1.0 / window, min_periods=window, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1.0 / window, min_periods=window, adjust=False).mean()

    rsi = pd.Series(np.nan, index=clean.index, dtype="float64")
    valid = avg_gain.notna() & avg_loss.notna()
    both_zero = valid & (avg_gain == 0.0) & (avg_loss == 0.0)
    only_gain = valid & (avg_gain > 0.0) & (avg_loss == 0.0)
    normal = valid & (avg_loss > 0.0)

    rsi.loc[both_zero] = 50.0
    rsi.loc[only_gain] = 100.0
    rs = avg_gain.loc[normal] / avg_loss.loc[normal]
    rsi.loc[normal] = 100.0 - (100.0 / (1.0 + rs))
    return rsi


def compute_technical_features(adj_close: pd.Series) -> pd.DataFrame:
    """Compute moving-average, momentum, RSI, drawdown, and high/low distance features."""
    clean = adj_close.astype("float64").where(adj_close > 0.0)

    sma_20 = clean.rolling(window=20, min_periods=20).mean()
    sma_50 = clean.rolling(window=50, min_periods=50).mean()
    sma_200 = clean.rolling(window=200, min_periods=200).mean()

    roll_peak_252 = clean.rolling(window=252, min_periods=1).max()
    roll_high_60 = clean.rolling(window=60, min_periods=20).max()
    roll_low_60 = clean.rolling(window=60, min_periods=20).min()

    return pd.DataFrame(
        {
            "price_to_sma_20": clean / sma_20 - 1.0,
            "price_to_sma_50": clean / sma_50 - 1.0,
            "price_to_sma_200": clean / sma_200 - 1.0,
            "sma_ratio_20_50": sma_20 / sma_50 - 1.0,
            "sma_ratio_50_200": sma_50 / sma_200 - 1.0,
            "momentum_20d": clean / clean.shift(20) - 1.0,
            "momentum_60d": clean / clean.shift(60) - 1.0,
            "rsi_14": compute_wilder_rsi(clean, window=14),
            "drawdown_from_peak_252d": clean / roll_peak_252 - 1.0,
            "dist_from_high_60d": clean / roll_high_60 - 1.0,
            "dist_from_low_60d": clean / roll_low_60 - 1.0,
        },
        index=adj_close.index,
    )
