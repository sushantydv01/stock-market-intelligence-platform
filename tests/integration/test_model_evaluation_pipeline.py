"""Integration test for the full Milestone 4 ML evaluation and reporting pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from market_intelligence.research.model_evaluation import run_model_evaluation_pipeline
from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore


def _seed_curated_db(data_dir: Path, n_days: int = 420) -> None:
    rng = np.random.default_rng(2026)
    dates = pd.bdate_range("2022-01-03", periods=n_days)
    ts = datetime.now(tz=UTC).isoformat()
    spy_r = rng.normal(0.0004, 0.01, size=n_days)
    aapl_r = 1.1 * spy_r + rng.normal(0.0002, 0.008, size=n_days)

    rows: list[dict[str, object]] = []
    for ticker, rets, p0 in [("SPY", spy_r, 400.0), ("AAPL", aapl_r, 150.0)]:
        adj = p0 * np.cumprod(1.0 + rets)
        for d, ap in zip(dates, adj, strict=True):
            rows.append(
                {
                    "date": d.date(),
                    "ticker": ticker,
                    "open": float(ap * 0.998),
                    "high": float(ap * 1.007),
                    "low": float(ap * 0.992),
                    "close": float(ap),
                    "adj_close": float(ap),
                    "volume": int(rng.integers(5_000_000, 20_000_000)),
                    "source": "synthetic",
                    "retrieved_at": ts,
                }
            )

    p_store = ParquetMarketStore(data_dir=data_dir)
    p_store.upsert_curated_prices(pd.DataFrame(rows))
    with DuckDBMarketStore(
        db_path=data_dir / "market_intelligence.duckdb",
        parquet_store=p_store,
    ) as db:
        db.register_views()


def test_model_evaluation_pipeline_e2e(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    reports_dir = tmp_path / "reports" / "model_evaluation"
    _seed_curated_db(data_dir)

    summary = run_model_evaluation_pipeline(
        data_dir=data_dir,
        reports_dir=reports_dir,
        tickers=["AAPL", "SPY"],
        benchmark_ticker="SPY",
        n_folds=3,
        test_fraction=0.20,
        purge_days=5,
    )
    assert summary["charts_generated"] == 8
    assert (data_dir / "features" / "market_features.parquet").exists()

    expected_reports = [
        "executive_summary.md",
        "methodology.md",
        "feature_inventory.csv",
        "forecast_metrics.csv",
        "walk_forward_results.csv",
        "baseline_comparison.csv",
        "feature_importance.csv",
        "prediction_errors.csv",
        "anomaly_events.csv",
        "regime_summary.csv",
        "regime_transitions.csv",
    ]
    for fname in expected_reports:
        assert (reports_dir / fname).exists(), f"Missing {fname}"

    expected_charts = [
        "predicted_vs_realized_5d.png",
        "model_error_distributions.png",
        "walk_forward_performance.png",
        "baseline_comparison.png",
        "feature_importance.png",
        "anomaly_timeline.png",
        "volatility_regimes.png",
        "regime_duration_transitions.png",
    ]
    for cname in expected_charts:
        p = reports_dir / "charts" / cname
        assert p.exists() and p.stat().st_size > 0, f"Missing/empty chart {cname}"

    with DuckDBMarketStore(db_path=data_dir / "market_intelligence.duckdb") as db:
        feats = db.get_market_features(tickers=["AAPL"])
        assert len(feats) == 420
