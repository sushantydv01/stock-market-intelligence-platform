"""Unit tests for causal Milestone 4 feature engineering and 5-session forward target."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from market_intelligence.features.feature_pipeline import (
    build_feature_matrix,
    build_forward_return_target,
)
from market_intelligence.features.technical_features import compute_wilder_rsi


def _synthetic_prices(n_days: int = 80) -> pd.DataFrame:
    dates = pd.bdate_range("2024-01-02", periods=n_days)
    rng = np.random.default_rng(7)
    rows: list[dict[str, object]] = []
    for ticker, start_p in [("AAA", 100.0), ("SPY", 400.0)]:
        rets = rng.normal(0.0005, 0.012, size=n_days)
        adj = start_p * np.cumprod(1.0 + rets)
        for d, ap in zip(dates, adj, strict=True):
            rows.append(
                {
                    "date": d.date(),
                    "ticker": ticker,
                    "open": float(ap * 0.998),
                    "high": float(ap * 1.008),
                    "low": float(ap * 0.991),
                    "close": float(ap),
                    "adj_close": float(ap),
                    "volume": int(rng.integers(1_000_000, 5_000_000)),
                }
            )
    return pd.DataFrame(rows)


def test_five_session_target_and_ticker_boundary_isolation() -> None:
    # Construct simple deterministic prices across 2 tickers with 8 rows each
    d1 = pd.bdate_range("2024-01-02", periods=8)
    df = pd.DataFrame(
        {
            "date": list(d1.date) + list(d1.date),
            "ticker": ["AAA"] * 8 + ["SPY"] * 8,
            "adj_close": [100.0 + i for i in range(8)] + [200.0 + 2 * i for i in range(8)],
        }
    )
    targets = build_forward_return_target(df, horizon=5)
    aaa_t = targets[targets["ticker"] == "AAA"].reset_index(drop=True)
    spy_t = targets[targets["ticker"] == "SPY"].reset_index(drop=True)

    # First 3 rows have exact 5-session forward returns; last 5 MUST be NaN (no ticker bleed!)
    assert aaa_t.loc[0, "target_fwd_5d_return"] == pytest.approx(105.0 / 100.0 - 1.0)
    assert aaa_t.loc[2, "target_fwd_5d_return"] == pytest.approx(107.0 / 102.0 - 1.0)
    assert aaa_t.loc[3:, "target_fwd_5d_return"].isna().all()
    assert spy_t.loc[0, "target_fwd_5d_return"] == pytest.approx(210.0 / 200.0 - 1.0)
    assert spy_t.loc[3:, "target_fwd_5d_return"].isna().all()


def test_features_have_zero_future_leakage() -> None:
    df = _synthetic_prices(n_days=90)
    feat_orig, feat_cols = build_feature_matrix(df, benchmark_ticker="SPY", horizon=5)

    # Mutate final 10 days for both tickers wildly
    df_mut = df.copy()
    last_dates = sorted(df_mut["date"].unique())[-10:]
    mask_future = df_mut["date"].isin(last_dates)
    df_mut.loc[mask_future, "adj_close"] = df_mut.loc[mask_future, "adj_close"] * 3.0
    df_mut.loc[mask_future, "close"] = df_mut.loc[mask_future, "close"] * 3.0
    df_mut.loc[mask_future, "volume"] = 999_999_999

    feat_mut, _ = build_feature_matrix(df_mut, benchmark_ticker="SPY", horizon=5)

    # Every single feature on dates prior to last_dates MUST remain identical
    cutoff = last_dates[0]
    sub_o = feat_orig[feat_orig["date"] < cutoff][["date", "ticker", *feat_cols]].reset_index(
        drop=True
    )
    sub_m = feat_mut[feat_mut["date"] < cutoff][["date", "ticker", *feat_cols]].reset_index(
        drop=True
    )
    pd.testing.assert_frame_equal(sub_o, sub_m, check_exact=False, rtol=1e-12, atol=1e-12)


def test_wilder_rsi_bounds_and_constant_series() -> None:
    idx = pd.bdate_range("2024-01-02", periods=25)
    const = pd.Series([100.0] * 25, index=idx)
    rsi_const = compute_wilder_rsi(const, window=14).dropna()
    assert np.allclose(rsi_const.values, 50.0)

    up = pd.Series([100.0 + i for i in range(25)], index=idx)
    rsi_up = compute_wilder_rsi(up, window=14).dropna()
    assert np.allclose(rsi_up.values, 100.0)
