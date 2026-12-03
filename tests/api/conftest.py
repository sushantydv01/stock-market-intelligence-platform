"""Shared synthetic DuckDB, Parquet, and evaluation fixtures for FastAPI tests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from apps.api.config import APISettings
from apps.api.main import create_app
from fastapi.testclient import TestClient

from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore


@dataclass
class SyntheticWorkspace:
    """Paths and settings for an isolated synthetic API test workspace."""

    root: Path
    data_dir: Path
    reports_dir: Path
    models_dir: Path
    settings: APISettings


def build_synthetic_workspace(root: Path, *, include_eval_csvs: bool = True) -> SyntheticWorkspace:
    """Populate deterministic Parquet, DuckDB, and Milestone 4 CSV fixtures without network."""
    data_dir = root / "data"
    reports_dir = root / "reports"
    models_dir = root / "models"
    eval_dir = reports_dir / "model_evaluation"
    eval_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2025-01-02", periods=160)
    retrieved_at = datetime.now(UTC).isoformat()

    price_frames: list[pd.DataFrame] = []
    action_rows: list[dict[str, object]] = []

    configs = {
        "AAPL": (180.0, 0.0008, 0.015),
        "MSFT": (380.0, 0.0006, 0.013),
        "SPY": (480.0, 0.0005, 0.010),
    }

    for ticker, (start_price, drift, vol) in configs.items():
        rets = rng.normal(drift, vol, size=len(dates))
        # Inject one clear drawdown and one outlier spike for deterministic anomaly & DD episodes
        rets[60] = -0.065
        rets[61] = 0.042
        adj_close = start_price * np.cumprod(1.0 + rets)
        # Keep raw close distinct from adj_close so overview & return separation are testable
        raw_close = adj_close * (1.03 if ticker != "SPY" else 1.01)
        vols = rng.integers(20_000_000, 60_000_000, size=len(dates))
        vols[60] = 240_000_000

        df = pd.DataFrame(
            {
                "date": dates.date,
                "ticker": ticker,
                "open": raw_close * 0.995,
                "high": raw_close * 1.01,
                "low": raw_close * 0.99,
                "close": raw_close,
                "adj_close": adj_close,
                "volume": vols,
                "source": "synthetic_fixture",
                "retrieved_at": retrieved_at,
            }
        )
        price_frames.append(df)

        if ticker in {"AAPL", "MSFT"}:
            action_rows.append(
                {
                    "ticker": ticker,
                    "effective_date": dates[40].date(),
                    "dividend_amount": 0.25 if ticker == "AAPL" else 0.75,
                    "stock_split_ratio": None,
                    "source": "synthetic_fixture",
                    "retrieved_at": retrieved_at,
                }
            )

    p_store = ParquetMarketStore(data_dir=data_dir)
    p_store.upsert_curated_prices(pd.concat(price_frames, ignore_index=True))
    p_store.upsert_curated_corporate_actions(pd.DataFrame(action_rows))

    # Reference risk-free rates
    rf_dir = data_dir / "reference"
    rf_dir.mkdir(parents=True, exist_ok=True)
    rf_df = pd.DataFrame(
        {
            "date": dates.date,
            "observation_date": dates.date,
            "series_id": "DGS3MO",
            "yield_pct": 4.25,
            "annualized_rate": 0.0425,
            "daily_rf_rate": 0.0425 / 252.0,
            "units": "percent",
            "yield_convention": "annualized_percent_over_252",
            "source": "fred",
            "retrieved_at": retrieved_at,
        }
    )
    rf_df.to_parquet(rf_dir / "risk_free_rates.parquet", index=False)

    # Engineered features parquet
    feat_dir = data_dir / "features"
    feat_dir.mkdir(parents=True, exist_ok=True)
    feat_df = pd.DataFrame(
        {
            "date": [d.date() for d in dates[:10] for _ in ("AAPL", "MSFT", "SPY")],
            "ticker": ["AAPL", "MSFT", "SPY"] * 10,
            "ret_1d": 0.001,
            "target_fwd_5d_return": 0.004,
        }
    )
    feat_df.to_parquet(feat_dir / "market_features.parquet", index=False)

    with DuckDBMarketStore(
        db_path=data_dir / "market_intelligence.duckdb", parquet_store=p_store
    ) as d_store:
        d_store.register_views()

    if include_eval_csvs:
        metric_rows = []
        base_rows = []
        for t in ("AAPL", "MSFT", "SPY"):
            for m, r2, rmse in (
                ("zero_return_baseline", -0.01, 0.041),
                ("historical_mean_baseline", -0.002, 0.040),
                ("ridge_regression", -0.05, 0.043),
                ("random_forest", 0.002, 0.0398),
            ):
                metric_rows.append(
                    {
                        "ticker": t,
                        "model": m,
                        "split": "final_test",
                        "train_obs": 100,
                        "test_obs": 50,
                        "purge_gap_sessions": 5,
                        "train_end_date": dates[99].date().isoformat(),
                        "test_start_date": dates[105].date().isoformat(),
                        "test_end_date": dates[-1].date().isoformat(),
                        "selected_ridge_alpha": 10.0 if m == "ridge_regression" else np.nan,
                        "selected_rf_max_depth": 3.0 if m == "random_forest" else np.nan,
                        "observations": 50,
                        "mae": rmse * 0.75,
                        "rmse": rmse,
                        "r2_oos": r2,
                        "directional_accuracy": 0.54,
                        "mean_prediction": 0.002,
                        "mean_realized": 0.003,
                        "prediction_bias": -0.001,
                    }
                )
                base_rows.append(
                    {
                        "ticker": t,
                        "model": m,
                        "rmse": rmse,
                        "mae": rmse * 0.75,
                        "r2_oos": r2,
                        "directional_accuracy": 0.54,
                        "rmse_vs_zero_diff": rmse - 0.041,
                        "rmse_vs_hist_mean_diff": rmse - 0.040,
                        "mae_vs_zero_diff": 0.0,
                        "mae_vs_hist_mean_diff": 0.0,
                        "beats_zero_rmse": rmse < 0.041,
                        "beats_hist_mean_rmse": rmse < 0.040,
                    }
                )
        pd.DataFrame(metric_rows).to_csv(eval_dir / "forecast_metrics.csv", index=False)
        pd.DataFrame(base_rows).to_csv(eval_dir / "baseline_comparison.csv", index=False)

    settings = APISettings(
        data_dir=data_dir,
        reports_dir=reports_dir,
        models_dir=models_dir,
        cors_origins=["http://localhost:3000"],
        cache_ttl_seconds=60,
    )
    return SyntheticWorkspace(
        root=root,
        data_dir=data_dir,
        reports_dir=reports_dir,
        models_dir=models_dir,
        settings=settings,
    )


@pytest.fixture()
def workspace(tmp_path: Path) -> SyntheticWorkspace:
    """Provide isolated synthetic workspace for API tests."""
    return build_synthetic_workspace(tmp_path)


@pytest.fixture()
def api_client(workspace: SyntheticWorkspace) -> TestClient:
    """FastAPI TestClient backed by the synthetic workspace."""
    app = create_app(settings=workspace.settings)
    with TestClient(app) as client:
        yield client
