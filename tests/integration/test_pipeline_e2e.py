"""Integration tests for the full 3-layer market data pipeline using mocked yfinance."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from market_intelligence.ingestion.market_data_pipeline import MarketDataPipeline
from market_intelligence.ingestion.yfinance_client import YFinanceClient
from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore


def _make_mock_download(
    *,
    fail_tickers: set[str] | None = None,
    recorded_calls: list[dict[str, object]] | None = None,
):
    fail_set = fail_tickers or set()

    def mock_download(**kwargs: object) -> pd.DataFrame:
        if recorded_calls is not None:
            recorded_calls.append(dict(kwargs))
        ticker = str(kwargs["tickers"]).upper()
        if ticker in fail_set:
            raise ConnectionError(f"Simulated upstream error for {ticker}")

        if ticker == "AAPL":
            idx = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
            idx.name = "Date"
            # Include one invalid OHLC row on 2024-01-04 to verify quarantine separation
            return pd.DataFrame(
                {
                    "Open": [185.0, 184.0, 186.0],
                    "High": [186.5, 185.5, 183.0],  # 183.0 < 186.0 -> invalid OHLC
                    "Low": [184.0, 183.0, 182.0],
                    "Close": [185.5, 184.2, 185.0],
                    "Adj Close": [184.0, 182.7, 183.5],
                    "Volume": [50_000_000, 48_000_000, 45_000_000],
                    "Dividends": [0.0, 0.24, 0.0],
                    "Stock Splits": [0.0, 0.0, 0.0],
                },
                index=idx,
            )

        idx = pd.to_datetime(["2024-01-02", "2024-01-03"])
        idx.name = "Date"
        return pd.DataFrame(
            {
                "Open": [370.0, 371.0],
                "High": [374.0, 375.0],
                "Low": [369.0, 370.0],
                "Close": [373.0, 374.0],
                "Adj Close": [370.0, 371.0],
                "Volume": [20_000_000, 21_000_000],
                "Dividends": [0.0, 0.0],
                "Stock Splits": [0.0, 0.0],
            },
            index=idx,
        )

    return mock_download


def test_end_to_end_pipeline_partial_failure_and_incremental_idempotency(tmp_path: Path) -> None:
    calls: list[dict[str, object]] = []
    client = YFinanceClient(
        max_retries=1,
        backoff_seconds=0.0,
        download_fn=_make_mock_download(fail_tickers={"BAD"}, recorded_calls=calls),
        sleep_fn=lambda _s: None,
    )
    parquet_store = ParquetMarketStore(data_dir=tmp_path)
    duckdb_store = DuckDBMarketStore(
        db_path=tmp_path / "market.duckdb",
        parquet_store=parquet_store,
    )
    pipeline = MarketDataPipeline(
        data_dir=tmp_path,
        client=client,
        parquet_store=parquet_store,
        duckdb_store=duckdb_store,
    )

    report_json = tmp_path / "reports" / "validation.json"
    report_txt = tmp_path / "reports" / "validation.txt"

    # Run 1: initial full ingestion with one failing ticker and one invalid OHLC row
    r1 = pipeline.run(
        tickers=["AAPL", "MSFT", "BAD"],
        mode="full",
        period="10y",
        report_json_path=report_json,
        report_summary_path=report_txt,
    )

    assert r1.overall_status == "partial_failure"
    assert r1.total_curated_records == 4  # 2 valid AAPL + 2 valid MSFT
    assert r1.total_invalid_records == 1  # 1 invalid AAPL row quarantined
    assert r1.total_corporate_actions == 1  # 1 AAPL dividend
    assert report_json.exists()
    assert report_txt.exists()

    # Verify raw, curated, quarantine Parquet files exist
    assert parquet_store.raw_price_path("AAPL").exists()
    assert parquet_store.raw_price_path("MSFT").exists()
    assert parquet_store.curated_prices_path.exists()
    assert parquet_store.quarantine_prices_path.exists()

    # Query DuckDB to verify Layer 3
    with duckdb_store as db:
        avail = db.get_data_availability()
        assert dict(zip(avail["ticker"], avail["row_count"], strict=True)) == {
            "AAPL": 2,
            "MSFT": 2,
        }
        aapl_prices = db.get_market_prices(tickers=["AAPL"])
        assert len(aapl_prices) == 2
        assert list(pd.to_datetime(aapl_prices["date"]).dt.date) == [
            date(2024, 1, 2),
            date(2024, 1, 3),
        ]
        actions = db.get_corporate_actions(tickers=["AAPL"])
        assert len(actions) == 1
        assert actions["dividend_amount"].iloc[0] == 0.24

    # Run 2: incremental refresh (simulate MSFT now failing while AAPL succeeds again)
    calls.clear()
    pipeline.client = YFinanceClient(
        max_retries=1,
        backoff_seconds=0.0,
        download_fn=_make_mock_download(fail_tickers={"MSFT"}, recorded_calls=calls),
        sleep_fn=lambda _s: None,
    )
    r2 = pipeline.run(
        tickers=["AAPL", "MSFT"],
        mode="incremental",
        overlap_days=7,
    )

    assert r2.overall_status == "partial_failure"
    # Verify incremental start date used overlap window (2024-01-03 - 7 days = 2023-12-27)
    aapl_call = next(c for c in calls if c["tickers"] == "AAPL")
    assert aapl_call["start"] == "2023-12-27"
    # Verify idempotency & failure isolation: curated counts unchanged, MSFT data preserved!
    assert r2.total_curated_records == 4
    with duckdb_store as db:
        avail_after = db.get_data_availability()
        assert dict(zip(avail_after["ticker"], avail_after["row_count"], strict=True)) == {
            "AAPL": 2,
            "MSFT": 2,
        }
