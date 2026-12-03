"""Mathematical and financial correctness tests for Milestone 7 portfolio engine."""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from market_intelligence.portfolio import (
    align_portfolio_price_matrix,
    analyze_portfolio_performance,
    simulate_portfolio,
    validate_portfolio_inputs,
)


def _make_wide_prices(dates_list: list[str], data: dict[str, list[float]]) -> pd.DataFrame:
    idx = pd.to_datetime(dates_list).date
    return pd.DataFrame(data, index=idx, dtype="float64")


def test_single_asset_100_percent_matches_asset_total_return() -> None:
    holdings, strategy, _ = validate_portfolio_inputs([("AAPL", 1.0)], initial_capital=10_000.0)
    wide = _make_wide_prices(
        ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"],
        {"AAPL": [100.0, 105.0, 99.75, 110.25]},
    )
    sim = simulate_portfolio(wide, holdings, initial_capital=10_000.0, strategy=strategy)

    expected_values = np.array([10_000.0, 10_500.0, 9_975.0, 11_025.0])
    np.testing.assert_allclose(sim.value_series.to_numpy(), expected_values, atol=1e-10)
    assert sim.cumulative_return == pytest.approx(0.1025, abs=1e-12)
    assert sim.allocations[0].current_weight == pytest.approx(1.0, abs=1e-12)
    assert sim.allocations[0].weight_drift == pytest.approx(0.0, abs=1e-12)
    assert sim.reconciliation_dollar_diff < 1e-10
    assert sim.reconciliation_return_diff < 1e-12


def test_buy_and_hold_hand_calculated_values_drift_and_negative_contributions() -> None:
    """Verify exact buy-and-hold units, drift, and positive/negative contributions."""
    holdings, strategy, _ = validate_portfolio_inputs(
        [("A", 0.60), ("B", 0.40)],
        initial_capital=10_000.0,
        strategy="buy_and_hold",
    )
    # Day 0: A=$100 (60u = $6,000), B=$50 (80u = $4,000) -> V0 = $10,000
    # Day 1: A=$110 ($6,600, +$600), B=$45 ($3,600, -$400) -> V1 = $10,200
    # Day 2: A=$120 ($7,200, +$1,200), B=$40 ($3,200, -$800) -> V2 = $10,400
    wide = _make_wide_prices(
        ["2025-01-02", "2025-01-03", "2025-01-06"],
        {"A": [100.0, 110.0, 120.0], "B": [50.0, 45.0, 40.0]},
    )
    sim = simulate_portfolio(wide, holdings, initial_capital=10_000.0, strategy=strategy)

    np.testing.assert_allclose(
        sim.value_series.to_numpy(), [10_000.0, 10_200.0, 10_400.0], atol=1e-9
    )
    assert sim.absolute_gain_loss == pytest.approx(400.0, abs=1e-9)
    assert sim.cumulative_return == pytest.approx(0.04, abs=1e-12)
    assert sim.rebalance_count == 0

    alloc_map = {a.ticker: a for a in sim.allocations}
    # Current weights must reflect market drift, NOT constant target weights (60/40)
    assert alloc_map["A"].current_weight == pytest.approx(7_200.0 / 10_400.0, abs=1e-12)
    assert alloc_map["B"].current_weight == pytest.approx(3_200.0 / 10_400.0, abs=1e-12)
    assert alloc_map["A"].weight_drift == pytest.approx(7_200.0 / 10_400.0 - 0.60, abs=1e-12)
    assert alloc_map["B"].weight_drift == pytest.approx(3_200.0 / 10_400.0 - 0.40, abs=1e-12)

    # Exact P&L and return contribution reconciliation (positive + negative contributions)
    assert alloc_map["A"].contribution_dollar == pytest.approx(1_200.0, abs=1e-9)
    assert alloc_map["B"].contribution_dollar == pytest.approx(-800.0, abs=1e-9)
    assert alloc_map["A"].contribution_return == pytest.approx(0.12, abs=1e-12)
    assert alloc_map["B"].contribution_return == pytest.approx(-0.08, abs=1e-12)
    assert sim.reconciliation_dollar_diff < 1e-9
    assert sim.reconciliation_return_diff < 1e-12

    # Confirm portfolio is NOT naive constant weighted daily average (~0.97 pp divergence here)
    naive_r1 = 0.60 * (10.0 / 100.0) + 0.40 * (-5.0 / 50.0)
    naive_r2 = 0.60 * (10.0 / 110.0) + 0.40 * (-5.0 / 45.0)
    naive_cum = (1.0 + naive_r1) * (1.0 + naive_r2) - 1.0
    assert abs(sim.cumulative_return - naive_cum) > 0.009


def test_monthly_quarterly_and_annual_rebalancing_restore_target_weights() -> None:
    holdings, _, _ = validate_portfolio_inputs([("A", 0.50), ("B", 0.50)], initial_capital=1_000.0)
    wide = _make_wide_prices(
        [
            "2025-01-30",  # Jan day 0: A=$100 (5u), B=$100 (5u)
            "2025-01-31",  # Jan day 1: A=$120, B=$80 -> V=$1,000 (drifted 60/40)
            "2025-02-03",  # Feb day 2: A=$132, B=$80 -> V=5*132+5*80=$1,060; rebalance -> $530/$530
            "2025-04-01",  # Q2 day 3: A=$132, B=$88 -> V=530 + (530/80)*88 = $1,113; rebalance
            "2026-01-02",  # 2026 day 4: new year -> rebalance
        ],
        {
            "A": [100.0, 120.0, 132.0, 132.0, 140.0],
            "B": [100.0, 80.0, 80.0, 88.0, 88.0],
        },
    )

    monthly = simulate_portfolio(wide, holdings, initial_capital=1_000.0, strategy="monthly")
    assert monthly.rebalance_dates == [date(2025, 2, 3), date(2025, 4, 1), date(2026, 1, 2)]
    assert monthly.rebalance_count == 3
    # Immediately after Feb 3 rebalance, weights must equal exact 50/50 target
    feb_weights = monthly.weights_history.loc[pd.Timestamp("2025-02-03")]
    assert feb_weights["A"] == pytest.approx(0.50, abs=1e-12)
    assert feb_weights["B"] == pytest.approx(0.50, abs=1e-12)
    # Verify exact hand-calculated value at Feb 3 ($1,060) and Apr 1 ($1,113)
    assert monthly.value_series.loc[pd.Timestamp("2025-02-03")] == pytest.approx(1_060.0, abs=1e-9)
    assert monthly.value_series.loc[pd.Timestamp("2025-04-01")] == pytest.approx(1_113.0, abs=1e-9)
    assert monthly.reconciliation_dollar_diff < 1e-9
    assert monthly.reconciliation_return_diff < 1e-12

    quarterly = simulate_portfolio(wide, holdings, initial_capital=1_000.0, strategy="quarterly")
    assert quarterly.rebalance_dates == [date(2025, 4, 1), date(2026, 1, 2)]
    assert quarterly.reconciliation_dollar_diff < 1e-9

    annual = simulate_portfolio(wide, holdings, initial_capital=1_000.0, strategy="annual")
    assert annual.rebalance_dates == [date(2026, 1, 2)]
    assert annual.reconciliation_dollar_diff < 1e-9


@pytest.mark.parametrize(
    "bad_holdings,capital,strategy,err_match",
    [
        ([], 10_000.0, "buy_and_hold", "at least one asset"),
        ([("AAPL", 0.50), ("aapl", 0.50)], 10_000.0, "buy_and_hold", "Duplicate ticker"),
        ([("AAPL", -0.10), ("SPY", 1.10)], 10_000.0, "buy_and_hold", "between 0.0 and 1.0"),
        ([("AAPL", 0.50), ("SPY", 0.40)], 10_000.0, "buy_and_hold", "not auto-normalized"),
        ([("AAPL", 0.60), ("SPY", 0.50)], 10_000.0, "buy_and_hold", "sum to 100.00%"),
        ([("AAPL", 1.0)], 0.0, "buy_and_hold", "greater than 0"),
        ([("AAPL", 1.0)], 10_000.0, "weekly", "Unsupported rebalancing strategy"),
    ],
)
def test_validation_rejects_invalid_weights_duplicates_and_parameters(
    bad_holdings: list[tuple[str, float]],
    capital: float,
    strategy: str,
    err_match: str,
) -> None:
    with pytest.raises(ValueError, match=err_match):
        validate_portfolio_inputs(bad_holdings, initial_capital=capital, strategy=strategy)


def test_missing_observations_are_excluded_never_forward_filled() -> None:
    # Asset B is missing 2025-01-03 -> must be excluded from common calendar
    df = pd.DataFrame(
        {
            "date": ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-02", "2025-01-06"],
            "ticker": ["AAPL", "AAPL", "AAPL", "MSFT", "MSFT"],
            "adj_close": [100.0, 102.0, 105.0, 200.0, 210.0],
        }
    )
    panel = align_portfolio_price_matrix(df, ["AAPL", "MSFT"])
    assert panel.common_trading_days == 2
    assert panel.union_trading_days == 3
    assert panel.excluded_dates == [date(2025, 1, 3)]

    # Insufficient overlapping days (<2) raises ValueError explicitly
    one_day = df[df["date"] == "2025-01-02"]
    with pytest.raises(ValueError, match="at least 2 overlapping trading days"):
        align_portfolio_price_matrix(one_day, ["AAPL", "MSFT"])


def test_risk_free_rate_never_zero_fabricated_and_benchmark_aligned() -> None:
    rng = np.random.default_rng(7)
    dates = pd.bdate_range("2024-01-02", periods=120)
    aapl = 150.0 * np.cumprod(1.0 + rng.normal(0.0008, 0.015, len(dates)))
    spy = 450.0 * np.cumprod(1.0 + rng.normal(0.0005, 0.010, len(dates)))
    wide = pd.DataFrame({"AAPL": aapl, "SPY": spy}, index=dates.date)

    holdings, _, _ = validate_portfolio_inputs(
        [("AAPL", 0.5), ("SPY", 0.5)], initial_capital=10_000.0
    )
    sim = simulate_portfolio(wide, holdings, initial_capital=10_000.0, strategy="buy_and_hold")

    # Without RF series -> Sharpe and Sortino MUST remain NaN cleanly, coverage 0.0
    no_rf = analyze_portfolio_performance(
        sim,
        rf_df=pd.DataFrame(),
        benchmark_prices=pd.Series(spy, index=pd.to_datetime(dates.date)),
        benchmark_ticker="SPY",
    )
    assert no_rf.risk_free_coverage_pct == 0.0
    assert math.isnan(float(no_rf.efficiency_summary["sharpe_ratio"]))
    assert math.isnan(float(no_rf.efficiency_summary["sortino_ratio"]))

    # With FRED RF series -> Sharpe, Sortino, beta, and rolling 60d benchmark metrics populate
    rf_df = pd.DataFrame(
        {
            "date": dates.date,
            "observation_date": dates.date,
            "series_id": "DGS3MO",
            "yield_pct": 4.5,
            "annualized_rate": 0.045,
            "daily_rf_rate": 0.045 / 252.0,
            "units": "percent",
            "yield_convention": "annualized_percent_over_252",
            "source": "FRED",
        }
    )
    with_rf = analyze_portfolio_performance(
        sim,
        rf_df=rf_df,
        benchmark_prices=pd.Series(spy, index=pd.to_datetime(dates.date)),
        benchmark_ticker="SPY",
    )
    assert with_rf.risk_free_source == "FRED:DGS3MO"
    assert with_rf.risk_free_coverage_pct == pytest.approx(1.0)
    assert math.isfinite(float(with_rf.efficiency_summary["sharpe_ratio"]))
    assert math.isfinite(float(with_rf.benchmark_relative["beta"]))
    assert not with_rf.rolling_benchmark_60d.dropna().empty
