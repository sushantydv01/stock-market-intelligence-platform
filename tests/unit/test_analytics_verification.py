"""Independent financial correctness and edge-case verification tests for Milestone 3."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from market_intelligence.analytics.benchmark import compute_benchmark_metrics
from market_intelligence.analytics.correlation import (
    compute_covariance_matrices,
    compute_return_correlation_matrices,
    compute_rolling_pairwise_correlations,
)
from market_intelligence.analytics.efficiency import compute_efficiency_metrics
from market_intelligence.analytics.returns import (
    compute_cumulative_returns,
    compute_log_returns,
    compute_rolling_returns,
    compute_simple_returns,
    prepare_price_series,
    summarize_returns,
)
from market_intelligence.analytics.risk import (
    compute_drawdown_series,
    compute_risk_metrics,
    compute_rolling_risk,
    extract_drawdown_episodes,
    historical_var_cvar,
)
from market_intelligence.analytics.risk_free import (
    align_risk_free_rates,
    annualized_to_daily_rate,
)
from market_intelligence.analytics.statistics import (
    compute_distribution_stats,
    compute_weekday_analysis,
    run_statistical_tests,
)
from market_intelligence.analytics.volatility_stress import compute_volume_and_price_action


def _price_series(vals: list[float], start: str = "2024-01-02") -> pd.Series:
    idx = pd.bdate_range(start=start, periods=len(vals))
    return pd.Series(vals, index=idx, dtype="float64")


def test_constant_prices_and_zero_volatility_no_div_zero() -> None:
    prices = _price_series([100.0] * 30)
    rets = compute_simple_returns(prices)
    assert len(rets) == 29
    assert np.allclose(rets.values, 0.0)

    ret_sum = summarize_returns(prices)
    assert ret_sum["cumulative_total_return"] == pytest.approx(0.0)
    assert ret_sum["cagr"] == pytest.approx(0.0)
    assert np.isnan(ret_sum["gain_loss_ratio"])

    risk_sum = compute_risk_metrics(rets)
    assert risk_sum["annualized_volatility"] == pytest.approx(0.0)
    assert risk_sum["max_drawdown"] == pytest.approx(0.0)

    eff = compute_efficiency_metrics(prices, rets)
    assert np.isnan(eff["sharpe_ratio"])
    assert np.isnan(eff["sortino_ratio"])
    assert np.isnan(eff["calmar_ratio"])

    tests = run_statistical_tests(rets)
    assert all(t["reject_at_5pct"] is None for t in tests)


def test_consistent_positive_and_negative_compounding() -> None:
    # Exact +1% daily return for 10 intervals (11 prices)
    pos_prices = _price_series([100.0 * (1.01**i) for i in range(11)])
    pos_rets = compute_simple_returns(pos_prices)
    pos_log = compute_log_returns(pos_prices)
    assert np.allclose(pos_rets.values, 0.01)
    assert np.allclose(pos_log.values, np.log(1.01))

    s_pos = summarize_returns(pos_prices)
    expected_cum = (1.01**10) - 1.0
    expected_cagr = (1.01**252) - 1.0
    assert s_pos["cumulative_total_return"] == pytest.approx(expected_cum, rel=1e-12)
    assert s_pos["cagr"] == pytest.approx(expected_cagr, rel=1e-12)
    assert s_pos["geometric_mean_daily_return"] == pytest.approx(0.01, rel=1e-12)
    assert s_pos["arithmetic_mean_daily_return"] == pytest.approx(0.01, rel=1e-12)

    # Consistent -2% daily return
    neg_prices = _price_series([100.0 * (0.98**i) for i in range(11)])
    neg_rets = compute_simple_returns(neg_prices)
    r_neg = compute_risk_metrics(neg_rets)
    assert r_neg["upside_volatility"] == pytest.approx(0.0)
    assert r_neg["downside_volatility"] == pytest.approx(0.02 * np.sqrt(252), rel=1e-12)
    assert r_neg["max_drawdown"] == pytest.approx((0.98**10) - 1.0, rel=1e-12)


def test_crash_and_recovery_drawdown_exact_values() -> None:
    # Wealth path: 100 -> 120 (peak) -> 60 (-50% trough) -> 90 -> 120 (recovered) -> 130
    prices = _price_series([100.0, 120.0, 60.0, 90.0, 120.0, 130.0])
    rets = compute_simple_returns(prices)
    dd = compute_drawdown_series(rets)
    episodes = extract_drawdown_episodes(dd)

    assert len(episodes) == 1
    ep = episodes.iloc[0]
    assert ep["max_drawdown"] == pytest.approx(-0.50)
    assert ep["recovered"]
    assert ep["peak_to_trough_days"] == 1
    assert ep["recovery_days"] == 2
    assert ep["total_duration_days"] == 2

    # 2 underwater days out of 5 return observations (60, 90)
    assert dd["is_underwater"].mean() == pytest.approx(2.0 / 5.0)
    var95, cvar95 = historical_var_cvar(rets, 0.95)
    assert cvar95 <= var95


def test_risk_free_alignment_prevents_future_lookahead() -> None:
    rf_df = pd.DataFrame(
        {
            "date": [date(2024, 1, 10), date(2024, 1, 20)],
            "annualized_rate": [0.04, 0.05],
        }
    )
    target = pd.Series([date(2024, 1, 5), date(2024, 1, 10), date(2024, 1, 15), date(2024, 1, 25)])
    aligned = align_risk_free_rates(target, rf_df)

    # 2024-01-05 precedes earliest Treasury observation -> MUST be NaN (never backfilled!)
    assert pd.isna(aligned.iloc[0])
    assert aligned.iloc[1] == pytest.approx(annualized_to_daily_rate(0.04))
    assert aligned.iloc[2] == pytest.approx(annualized_to_daily_rate(0.04))
    assert aligned.iloc[3] == pytest.approx(annualized_to_daily_rate(0.05))

    # Mutating future observation (2024-01-20 -> 0.20) must not alter 2024-01-15
    rf_future_mutated = rf_df.copy()
    rf_future_mutated.loc[1, "annualized_rate"] = 0.20
    aligned_mut = align_risk_free_rates(target, rf_future_mutated)
    assert aligned_mut.iloc[2] == pytest.approx(aligned.iloc[2])


def test_no_lookahead_in_rolling_metrics_and_no_ticker_bleed() -> None:
    df = pd.DataFrame(
        [
            {"date": "2024-01-02", "ticker": "AAA", "adj_close": 100.0},
            {"date": "2024-01-03", "ticker": "AAA", "adj_close": 110.0},
            {"date": "2024-01-04", "ticker": "AAA", "adj_close": 121.0},
            {"date": "2024-01-05", "ticker": "AAA", "adj_close": 133.1},
            {"date": "2024-01-02", "ticker": "BBB", "adj_close": 500.0},
        ]
    )
    p_aaa = prepare_price_series(df, ticker="AAA", price_col="adj_close")
    assert len(p_aaa) == 4  # BBB must not contaminate AAA

    roll_ret_orig = compute_rolling_returns(p_aaa, windows={"2d": 2})
    p_aaa_mut = p_aaa.copy()
    p_aaa_mut.iloc[-1] = 999.0  # change final day only
    roll_ret_mut = compute_rolling_returns(p_aaa_mut, windows={"2d": 2})
    assert roll_ret_orig["rolling_return_2d"].iloc[2] == pytest.approx(
        roll_ret_mut["rolling_return_2d"].iloc[2]
    )

    rets_long = _price_series([100.0 + i for i in range(15)])
    r_rets = compute_simple_returns(rets_long)
    rr_orig = compute_rolling_risk(r_rets, window=5)
    r_mut = r_rets.copy()
    r_mut.iloc[-1] = -0.50
    rr_mut = compute_rolling_risk(r_mut, window=5)
    assert rr_orig["rolling_vol_5d"].iloc[8] == pytest.approx(rr_mut["rolling_vol_5d"].iloc[8])


def test_non_overlapping_dates_missing_sessions_and_return_vs_price_corr() -> None:
    # Non-overlapping tickers -> benchmark metrics return NaN cleanly
    r_a = pd.Series([0.01, -0.01, 0.02], index=pd.bdate_range("2024-01-02", periods=3))
    r_b = pd.Series([0.01, 0.02, -0.01], index=pd.bdate_range("2024-06-03", periods=3))
    bm = compute_benchmark_metrics(r_a, r_b, min_obs=2)
    assert bm["aligned_observations"] == 0
    assert np.isnan(bm["beta"])
    assert np.isnan(bm["jensens_alpha"])

    # Two upward-trending prices whose daily oscillations are negatively correlated
    idx = pd.bdate_range("2024-01-02", periods=21)
    p1 = [100.0 * (1.01**i) * (1.02 if i % 2 == 0 else 0.98) for i in range(21)]
    p2 = [100.0 * (1.01**i) * (0.98 if i % 2 == 0 else 1.02) for i in range(21)]
    s1 = pd.Series(p1, index=idx)
    s2 = pd.Series(p2, index=idx)
    assert s1.corr(s2) > 0.75  # nominal levels spuriously positively correlated!

    returns_wide = pd.DataFrame({"A": compute_simple_returns(s1), "B": compute_simple_returns(s2)})
    pearson, spearman = compute_return_correlation_matrices(returns_wide)
    assert pearson.loc["A", "B"] < -0.90  # true daily returns are negatively correlated!
    assert spearman.loc["A", "B"] < -0.50

    daily_cov, ann_cov = compute_covariance_matrices(returns_wide)
    assert np.allclose(ann_cov.values, daily_cov.values * 252.0)

    roll_corr = compute_rolling_pairwise_correlations(returns_wide, windows=(5,))
    assert "corr_A_B_5d" in roll_corr.columns


def test_short_window_and_corporate_action_adj_vs_raw_separation() -> None:
    # 2-for-1 split + $1 dividend on day 2: raw close drops 200->100, adj_close stays smooth
    dates = pd.bdate_range("2024-01-02", periods=4)
    df = pd.DataFrame(
        {
            "date": dates,
            "ticker": "SPLT",
            "open": [199.0, 200.0, 100.0, 101.0],
            "high": [202.0, 201.0, 102.0, 103.0],
            "low": [198.0, 199.0, 99.0, 100.0],
            "close": [200.0, 200.0, 100.0, 102.0],
            "adj_close": [100.0, 100.0, 100.0, 102.0],
            "volume": [1000, 1000, 2000, 2000],
        }
    )
    adj_rets = compute_simple_returns(prepare_price_series(df, price_col="adj_close"))
    assert adj_rets.tolist() == pytest.approx([0.0, 0.0, 0.02])
    cum = compute_cumulative_returns(adj_rets)
    assert cum.iloc[-1] == pytest.approx(0.02)

    # Raw OHLCV price-action keeps raw close separate
    vol_df, vol_sum = compute_volume_and_price_action(df, ticker="SPLT")
    assert vol_df["raw_close_return"].iloc[2] == pytest.approx(-0.50)
    assert vol_sum["observations"] == 4

    # Short sample distribution/weekday stats do not raise
    dist = compute_distribution_stats(adj_rets)
    assert dist["observations"] == 3
    wd = compute_weekday_analysis(adj_rets)
    assert wd["observations"].sum() == 3
