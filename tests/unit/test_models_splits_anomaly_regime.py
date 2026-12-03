"""Unit tests for purged splits, train-only preprocessing, models, anomalies, and regimes."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from market_intelligence.models.anomaly.detector import detect_market_anomalies
from market_intelligence.models.forecasting.baselines import (
    HistoricalMeanBaseline,
    ZeroReturnBaseline,
    compute_regression_metrics,
)
from market_intelligence.models.forecasting.explainability import compute_explainability_table
from market_intelligence.models.forecasting.forecasters import (
    evaluate_ticker_forecasters,
    make_ridge_pipeline,
)
from market_intelligence.models.forecasting.splits import build_chronological_splits
from market_intelligence.models.regimes.detector import classify_volatility_regimes


def test_chronological_splits_enforce_purge_gap_and_monotonic_order() -> None:
    dates = pd.Series(pd.bdate_range("2020-01-02", periods=500).date)
    split = build_chronological_splits(
        dates,
        n_folds=4,
        test_fraction=0.20,
        purge_days=5,
        min_train_size=150,
    )

    assert len(split.folds) == 4
    for fold in split.folds:
        # Strict chronological ordering + >= 5-session purge gap
        assert fold.train_end_date < fold.val_start_date
        assert int(fold.val_idx[0] - fold.train_idx[-1] - 1) == 5

    assert split.final_train_end_date < split.final_test_start_date
    assert int(split.final_test_idx[0] - split.final_train_idx[-1] - 1) == 5

    # Unsorted dates must raise
    with pytest.raises(ValueError, match="sorted chronologically"):
        build_chronological_splits(dates.iloc[::-1].reset_index(drop=True))


def test_train_only_preprocessing_and_baselines() -> None:
    rng = np.random.default_rng(11)
    X_train = rng.normal(0.0, 1.0, size=(100, 3))
    X_train[0, 0] = np.nan
    y_train = 0.02 * X_train[:, 0] + rng.normal(0.0, 0.01, size=100)
    y_train[0] = 0.01

    X_val = rng.normal(50.0, 10.0, size=(30, 3))  # deliberately shifted distribution

    pipe_a = make_ridge_pipeline(alpha=10.0).fit(X_train, y_train)
    mean_a = HistoricalMeanBaseline().fit(X_train, y_train)
    zero_a = ZeroReturnBaseline().fit(X_train, y_train)

    expected_mean0 = float(
        np.mean(np.where(np.isnan(X_train[:, 0]), np.nanmedian(X_train[:, 0]), X_train[:, 0]))
    )
    assert pipe_a.named_steps["scaler"].mean_[0] == pytest.approx(expected_mean0, rel=1e-6)
    # Verify scaler never saw X_val mean (~50.0)
    assert abs(pipe_a.named_steps["scaler"].mean_[0]) < 1.0
    assert np.allclose(zero_a.predict(X_val), 0.0)
    assert np.allclose(mean_a.predict(X_val), np.mean(y_train))

    metrics = compute_regression_metrics(np.array([0.01, -0.02, 0.03]), np.array([0.01, 0.0, 0.02]))
    assert metrics["mae"] == pytest.approx((0.0 + 0.02 + 0.01) / 3.0)
    assert "r2_oos" in metrics
    assert "prediction_bias" in metrics


def test_forecaster_evaluation_and_explainability_on_synthetic_data() -> None:
    rng = np.random.default_rng(123)
    n = 420
    dates = pd.bdate_range("2022-01-03", periods=n).date
    f1 = rng.normal(0.0, 1.0, size=n)
    f2 = rng.normal(0.0, 1.0, size=n)
    target = 0.01 * f1 + rng.normal(0.0, 0.02, size=n)

    df_sup = pd.DataFrame(
        {
            "date": dates,
            "ticker": "TEST",
            "f1": f1,
            "f2": f2,
            "target_fwd_5d_return": target,
        }
    )
    split = build_chronological_splits(
        df_sup["date"],
        n_folds=3,
        test_fraction=0.20,
        purge_days=5,
        min_train_size=120,
    )
    bundle = evaluate_ticker_forecasters("TEST", df_sup, ["f1", "f2"], split)
    assert len(bundle.test_metrics_df) == 4
    assert len(bundle.walk_forward_df) == 12

    imp = compute_explainability_table(bundle, df_sup, split.final_test_idx, n_repeats=4)
    assert list(imp.columns)[:2] == ["ticker", "feature"]
    assert len(imp) == 2


def test_anomaly_detector_and_regime_classifier() -> None:
    rng = np.random.default_rng(99)
    n = 120
    dates = pd.bdate_range("2024-01-02", periods=n).date
    rets = rng.normal(0.0005, 0.008, size=n)
    vols = rng.integers(1_000_000, 1_500_000, size=n).astype("float64")
    # Inject a clear return + volume spike on day 90
    rets[90] = -0.15
    vols[90] = 25_000_000.0

    adj = 100.0 * np.cumprod(1.0 + rets)
    df = pd.DataFrame(
        {
            "date": dates,
            "ticker": "SYN",
            "open": adj,
            "high": adj * 1.005,
            "low": adj * 0.995,
            "close": adj,
            "adj_close": adj,
            "volume": vols,
        }
    )
    df.loc[90, "high"] = adj[90] * 1.08
    df.loc[90, "low"] = adj[90] * 0.92

    anomalies = detect_market_anomalies(df, window=40, min_periods=20, z_threshold=3.5)
    assert not anomalies.empty
    day90_types = set(anomalies[anomalies["date"] == dates[90]]["anomaly_type"])
    assert "return_outlier" in day90_types
    assert "volume_spike" in day90_types

    reg_res = classify_volatility_regimes(df, ticker="SYN", train_fraction=0.80, vol_window=20)
    assert set(reg_res.regime_summary_df["regime"]) == {
        "Low Volatility",
        "Normal Volatility",
        "High Volatility",
    }
    row_sums = reg_res.transition_matrix_df[
        ["Low Volatility", "Normal Volatility", "High Volatility"]
    ].sum(axis=1)
    assert np.allclose(row_sums[row_sums > 0], 1.0)
