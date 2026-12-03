"""Regression tests for official FRED DGS3MO ingestion, fallback, and leakage prevention."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from market_intelligence.analytics.efficiency import compute_efficiency_metrics
from market_intelligence.analytics.risk_free import align_risk_free_rates
from market_intelligence.ingestion.risk_free_rate import (
    fetch_and_store_risk_free_rates,
    parse_fred_yield_csv,
)
from market_intelligence.ingestion.yfinance_client import YFinanceClient


def test_parse_fred_csv_drops_missing_holidays_without_zero_fabrication() -> None:
    csv_text = (
        "observation_date,DGS3MO\n2024-01-02,5.38\n2024-01-03,\n2024-01-04,.\n2024-01-05,5.40\n"
    )
    df = parse_fred_yield_csv(csv_text, retrieved_at="2024-01-06T00:00:00Z")

    assert len(df) == 2
    assert list(df["date"]) == [date(2024, 1, 2), date(2024, 1, 5)]
    assert list(df["source"].unique()) == ["FRED"]
    assert list(df["series_id"].unique()) == ["DGS3MO"]
    assert df["units"].iloc[0] == "percent_per_annum"
    assert df["annualized_rate"].iloc[0] == pytest.approx(0.0538)

    # Align across holiday gap backward-only (Jan 3 & Jan 4 get Jan 2 rate, NOT Jan 5)
    target = pd.Series([date(2024, 1, 1), date(2024, 1, 3), date(2024, 1, 4), date(2024, 1, 5)])
    aligned = align_risk_free_rates(target, df)
    assert pd.isna(aligned.iloc[0])
    assert aligned.iloc[1] == pytest.approx(df["daily_rf_rate"].iloc[0])
    assert aligned.iloc[2] == pytest.approx(df["daily_rf_rate"].iloc[0])
    assert aligned.iloc[3] == pytest.approx(df["daily_rf_rate"].iloc[1])


def test_fred_fallback_is_explicitly_tagged_or_raises(tmp_path: Path) -> None:
    def failing_fred(_series_id: str) -> str:
        raise ConnectionError("FRED unreachable")

    with pytest.raises(RuntimeError, match="Failed to retrieve official FRED"):
        fetch_and_store_risk_free_rates(
            data_dir=tmp_path,
            allow_yfinance_fallback=False,
            fred_fetch_fn=failing_fred,
        )

    def mock_yf_download(**_kwargs: object) -> pd.DataFrame:
        idx = pd.to_datetime(["2024-01-02", "2024-01-03"])
        idx.name = "Date"
        return pd.DataFrame(
            {
                "Open": [5.2, 5.3],
                "High": [5.2, 5.3],
                "Low": [5.2, 5.3],
                "Close": [5.2, 5.3],
                "Adj Close": [5.2, 5.3],
                "Volume": [0, 0],
            },
            index=idx,
        )

    fallback_df = fetch_and_store_risk_free_rates(
        data_dir=tmp_path,
        allow_yfinance_fallback=True,
        fred_fetch_fn=failing_fred,
        yf_client=YFinanceClient(
            max_retries=1,
            backoff_seconds=0.0,
            download_fn=mock_yf_download,
            sleep_fn=lambda _s: None,
        ),
    )
    assert list(fallback_df["source"].unique()) == ["yfinance_fallback"]
    assert list(fallback_df["series_id"].unique()) == ["^IRX"]


def test_efficiency_metrics_never_silently_substitutes_zero_when_rf_missing() -> None:
    idx = pd.bdate_range("2024-01-02", periods=5)
    prices = pd.Series([100.0, 101.0, 103.0, 102.0, 105.0], index=idx)
    rets = prices.pct_change().dropna()
    eff = compute_efficiency_metrics(prices, rets, rf_daily=None, beta=1.0)
    assert eff["rf_coverage_pct"] == 0.0
    assert np.isnan(eff["sharpe_ratio"])
    assert np.isnan(eff["sortino_ratio"])
    assert np.isnan(eff["treynor_ratio"])
