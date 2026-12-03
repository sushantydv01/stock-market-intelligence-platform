"""Integration test for the reproducible Milestone 3 EDA research pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from market_intelligence.research.eda_pipeline import run_eda_research
from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore


def _seed_synthetic_market_db(data_dir: Path) -> None:
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2022-01-03", periods=160)
    ts = datetime.now(tz=UTC).isoformat()

    # Construct SPY, AAPL, MSFT with realistic non-zero variance
    bench_rets = rng.normal(0.0004, 0.01, size=len(dates))
    aapl_rets = 1.15 * bench_rets + rng.normal(0.0002, 0.008, size=len(dates))
    msft_rets = 1.05 * bench_rets + rng.normal(0.0001, 0.007, size=len(dates))

    rows: list[dict[str, object]] = []
    for ticker, rets, start_p in [
        ("SPY", bench_rets, 400.0),
        ("AAPL", aapl_rets, 150.0),
        ("MSFT", msft_rets, 300.0),
    ]:
        adj_p = start_p * np.cumprod(1.0 + rets)
        raw_p = adj_p * 1.02  # simulate small cumulative dividend adjustment difference
        for d, a_p, r_p in zip(dates, adj_p, raw_p, strict=True):
            rows.append(
                {
                    "date": d.date(),
                    "ticker": ticker,
                    "open": float(r_p * 0.998),
                    "high": float(r_p * 1.006),
                    "low": float(r_p * 0.992),
                    "close": float(r_p),
                    "adj_close": float(a_p),
                    "volume": int(rng.integers(10_000_000, 50_000_000)),
                    "source": "synthetic_fixture",
                    "retrieved_at": ts,
                }
            )

    p_store = ParquetMarketStore(data_dir=data_dir)
    p_store.upsert_curated_prices(pd.DataFrame(rows))

    rf_df = pd.DataFrame(
        {
            "date": [d.date() for d in dates],
            "observation_date": [d.date() for d in dates],
            "series_id": "DGS3MO",
            "yield_pct": 4.0,
            "annualized_rate": 0.04,
            "daily_rf_rate": (1.04 ** (1.0 / 252.0)) - 1.0,
            "units": "percent_per_annum",
            "yield_convention": "constant_maturity_3m_bey_compounded_252d",
            "source": "FRED",
            "retrieved_at": ts,
        }
    )
    ref_dir = data_dir / "reference"
    ref_dir.mkdir(parents=True, exist_ok=True)
    rf_df.to_parquet(ref_dir / "risk_free_rates.parquet", index=False)

    with DuckDBMarketStore(
        db_path=data_dir / "market_intelligence.duckdb",
        parquet_store=p_store,
    ) as db:
        db.register_views()


def test_run_eda_research_generates_all_deliverables(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    reports_dir = tmp_path / "reports" / "eda"
    _seed_synthetic_market_db(data_dir)

    result = run_eda_research(
        data_dir=data_dir,
        reports_dir=reports_dir,
        tickers=["AAPL", "MSFT", "SPY"],
        benchmark_ticker="SPY",
        refresh_rf=False,
    )

    assert result["charts_generated"] == 12
    expected_files = [
        "findings.md",
        "executive_summary.md",
        "ticker_summary.csv",
        "annual_performance.csv",
        "monthly_performance.csv",
        "monthly_seasonality.csv",
        "quarterly_performance.csv",
        "weekday_analysis.csv",
        "correlation_matrix.csv",
        "covariance_matrix.csv",
        "risk_metrics.csv",
        "rolling_metrics.csv",
        "drawdown_analysis.csv",
        "stress_periods.csv",
        "volume_analysis.csv",
        "statistical_tests.csv",
        "sensitivity_checks.csv",
    ]
    for fname in expected_files:
        assert (reports_dir / fname).exists(), f"Missing {fname}"

    expected_charts = [
        "adjusted_price_history.png",
        "cumulative_returns.png",
        "daily_return_distribution.png",
        "rolling_volatility.png",
        "drawdown_curves.png",
        "risk_return_scatter.png",
        "return_correlation_heatmap.png",
        "rolling_correlation.png",
        "monthly_returns_heatmap.png",
        "annual_performance.png",
        "weekday_returns.png",
        "volume_analysis.png",
    ]
    for cname in expected_charts:
        p = reports_dir / "charts" / cname
        assert p.exists() and p.stat().st_size > 0, f"Missing/empty chart {cname}"

    summary_df = pd.read_csv(reports_dir / "ticker_summary.csv")
    assert set(summary_df["ticker"]) == {"AAPL", "MSFT", "SPY"}
    assert "sharpe_ratio" in summary_df.columns
    assert "jensens_alpha" in summary_df.columns
