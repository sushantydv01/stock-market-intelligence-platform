"""Causal benchmark-relative features computed against aligned SPY daily returns."""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def compute_benchmark_features(
    asset_adj_close: pd.Series,
    benchmark_adj_close: pd.Series,
    *,
    is_benchmark: bool = False,
) -> pd.DataFrame:
    """Compute causal SPY benchmark features on aligned trading dates ``<= t``."""
    a_clean = asset_adj_close.astype("float64").where(asset_adj_close > 0.0)
    b_clean = benchmark_adj_close.reindex(a_clean.index).astype("float64")
    b_clean = b_clean.where(b_clean > 0.0)

    a_ret_1d = a_clean.pct_change(fill_method=None)
    b_ret_1d = b_clean.pct_change(fill_method=None)
    a_ret_20d = a_clean / a_clean.shift(20) - 1.0
    b_ret_20d = b_clean / b_clean.shift(20) - 1.0

    b_vol_20d = b_ret_1d.rolling(window=20, min_periods=20).std(ddof=1) * np.sqrt(
        TRADING_DAYS_PER_YEAR
    )

    if is_benchmark:
        rel_ret_1d = pd.Series(0.0, index=a_clean.index, dtype="float64")
        rel_mom_20d = pd.Series(0.0, index=a_clean.index, dtype="float64")
        roll_beta_60d = pd.Series(1.0, index=a_clean.index, dtype="float64")
        roll_corr_60d = pd.Series(1.0, index=a_clean.index, dtype="float64")
    else:
        rel_ret_1d = a_ret_1d - b_ret_1d
        rel_mom_20d = a_ret_20d - b_ret_20d
        cov_ab = a_ret_1d.rolling(window=60, min_periods=60).cov(b_ret_1d)
        var_b = b_ret_1d.rolling(window=60, min_periods=60).var(ddof=1)
        roll_beta_60d = cov_ab / var_b.where(var_b > 1e-16)
        roll_corr_60d = a_ret_1d.rolling(window=60, min_periods=60).corr(b_ret_1d)

    return pd.DataFrame(
        {
            "spy_ret_lag_1": b_ret_1d.shift(1),
            "spy_ret_5d": b_clean / b_clean.shift(5) - 1.0,
            "spy_ret_20d": b_ret_20d,
            "rel_ret_1d_vs_spy": rel_ret_1d,
            "rel_momentum_20d_vs_spy": rel_mom_20d,
            "rolling_beta_60d_vs_spy": roll_beta_60d,
            "rolling_corr_60d_vs_spy": roll_corr_60d,
            "spy_vol_20d": b_vol_20d,
        },
        index=a_clean.index,
    )
