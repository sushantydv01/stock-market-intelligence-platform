"""Validation unit tests covering duplicates, OHLC invariants, missing values, and reports."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from market_intelligence.validation.market_data_validation import (
    count_unobserved_weekdays,
    validate_market_prices,
)
from market_intelligence.validation.validation_report import (
    PipelineValidationReport,
    TickerValidationSummary,
    write_validation_report,
)


def test_validate_market_prices_detects_duplicates_and_preserves_zero_volume() -> None:
    df = pd.DataFrame(
        [
            {
                "date": "2024-01-02",
                "ticker": "aapl",
                "open": 100.0,
                "high": 105.0,
                "low": 99.0,
                "close": 104.0,
                "adj_close": 103.0,
                "volume": 0,  # legitimate zero volume must be preserved
                "source": "yfinance",
                "retrieved_at": "2024-01-02T20:00:00Z",
            },
            {
                "date": "2024-01-02",
                "ticker": "AAPL",
                "open": 100.0,
                "high": 105.0,
                "low": 99.0,
                "close": 104.5,
                "adj_close": 103.5,
                "volume": 0,
                "source": "yfinance",
                "retrieved_at": "2024-01-03T20:00:00Z",
            },
        ]
    )

    res = validate_market_prices(df)
    assert res.raw_row_count == 2
    assert res.duplicate_count == 1
    assert len(res.accepted) == 1
    assert res.accepted.loc[0, "close"] == 104.5
    assert res.accepted.loc[0, "volume"] == 0
    assert len(res.rejected) == 1
    assert "duplicate_ticker_date" in res.rejected.loc[0, "validation_reason"]


def test_validate_market_prices_quarantines_invalid_ohlc_and_missing_values() -> None:
    df = pd.DataFrame(
        [
            # Valid row
            {
                "date": "2024-01-02",
                "ticker": "MSFT",
                "open": 370.0,
                "high": 375.0,
                "low": 368.0,
                "close": 374.0,
                "adj_close": 372.0,
                "volume": 10000,
                "source": "yfinance",
                "retrieved_at": "2024-01-03T00:00:00Z",
            },
            # Invalid OHLC (high < close, low > open)
            {
                "date": "2024-01-03",
                "ticker": "MSFT",
                "open": 370.0,
                "high": 372.0,
                "low": 371.0,
                "close": 375.0,
                "adj_close": 375.0,
                "volume": 10000,
                "source": "yfinance",
                "retrieved_at": "2024-01-03T00:00:00Z",
            },
            # Missing adj_close and negative volume
            {
                "date": "2024-01-04",
                "ticker": "MSFT",
                "open": 370.0,
                "high": 375.0,
                "low": 368.0,
                "close": 372.0,
                "adj_close": np.nan,
                "volume": -5,
                "source": "yfinance",
                "retrieved_at": "2024-01-03T00:00:00Z",
            },
        ]
    )

    res = validate_market_prices(df)
    assert len(res.accepted) == 1
    assert len(res.rejected) == 2
    assert res.invalid_ohlc_relationships == 1
    assert res.missing_required_fields == 1
    assert res.invalid_numeric_values == 1
    assert res.missing_or_invalid_adj_close == 1
    assert "ohlc_high_lt_close" in res.rejected.loc[0, "validation_reason"]
    assert "missing_adj_close" in res.rejected.loc[1, "validation_reason"]
    assert "negative_volume" in res.rejected.loc[1, "validation_reason"]


def test_unobserved_weekdays_and_report_writing(tmp_path: Path) -> None:
    # Tue Jan 2 and Fri Jan 5 -> Wed Jan 3 & Thu Jan 4 unobserved (2 weekdays)
    dates = pd.Series([date(2024, 1, 2), date(2024, 1, 5)])
    assert count_unobserved_weekdays(dates) == 2

    report = PipelineValidationReport(
        run_id="20240105T000000Z",
        generated_at="2024-01-05T00:00:00Z",
        source="yfinance",
        mode="full",
        overall_status="success",
        total_raw_records=10,
        total_curated_records=10,
        total_invalid_records=0,
        total_corporate_actions=1,
        tickers=[
            TickerValidationSummary(
                ticker="AAPL",
                ingestion_status="success",
                raw_row_count=10,
                accepted_row_count=10,
                earliest_date=date(2024, 1, 2),
                latest_date=date(2024, 1, 15),
                corporate_action_count=1,
            )
        ],
    )
    json_path = tmp_path / "report.json"
    txt_path = tmp_path / "summary.txt"
    write_validation_report(report, json_path, txt_path)
    assert json_path.exists()
    assert txt_path.exists()
    assert "AAPL" in txt_path.read_text(encoding="utf-8")
