"""Unit tests for Parquet and DuckDB storage layers."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore


def _sample_curated_prices() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "date": date(2024, 1, 2),
                "ticker": "AAPL",
                "open": 185.123456789,
                "high": 186.5,
                "low": 184.0,
                "close": 185.64,
                "adj_close": 184.123456789,
                "volume": 50000000,
                "source": "yfinance",
                "retrieved_at": "2024-01-03T00:00:00Z",
            },
            {
                "date": date(2024, 1, 3),
                "ticker": "AAPL",
                "open": 184.22,
                "high": 185.88,
                "low": 183.43,
                "close": 184.25,
                "adj_close": 182.75,
                "volume": 48000000,
                "source": "yfinance",
                "retrieved_at": "2024-01-03T00:00:00Z",
            },
            {
                "date": date(2024, 1, 2),
                "ticker": "SPY",
                "open": 472.0,
                "high": 473.5,
                "low": 470.5,
                "close": 472.65,
                "adj_close": 465.10,
                "volume": 75000000,
                "source": "yfinance",
                "retrieved_at": "2024-01-03T00:00:00Z",
            },
        ]
    )


def test_parquet_store_upsert_idempotency_and_float64_precision(tmp_path: Path) -> None:
    store = ParquetMarketStore(data_dir=tmp_path)
    df = _sample_curated_prices()

    store.upsert_curated_prices(df)
    # Re-upsert overlapping record with updated close and newer retrieved_at
    overlap = df.iloc[[0]].copy()
    overlap["close"] = 185.99
    overlap["retrieved_at"] = "2024-01-04T00:00:00Z"
    store.upsert_curated_prices(overlap)

    loaded = store.read_curated_prices()
    assert len(loaded) == 3
    aapl_jan2 = loaded[(loaded["ticker"] == "AAPL") & (loaded["date"] == date(2024, 1, 2))]
    assert len(aapl_jan2) == 1
    assert aapl_jan2["close"].iloc[0] == 185.99
    # Verify float64 precision is preserved (not truncated to float32)
    assert aapl_jan2["adj_close"].iloc[0] == 184.123456789
    assert store.get_latest_curated_date("AAPL") == date(2024, 1, 3)


def test_duckdb_store_queries_and_availability(tmp_path: Path) -> None:
    parquet_store = ParquetMarketStore(data_dir=tmp_path)
    parquet_store.upsert_curated_prices(_sample_curated_prices())
    parquet_store.upsert_curated_corporate_actions(
        pd.DataFrame(
            [
                {
                    "ticker": "AAPL",
                    "effective_date": date(2024, 2, 9),
                    "dividend_amount": 0.24,
                    "stock_split_ratio": None,
                    "source": "yfinance",
                    "retrieved_at": "2024-02-10T00:00:00Z",
                }
            ]
        )
    )

    with DuckDBMarketStore(
        db_path=tmp_path / "market.duckdb",
        parquet_store=parquet_store,
    ) as db:
        db.register_views()

        avail = db.get_data_availability()
        assert list(avail["ticker"]) == ["AAPL", "SPY"]
        assert list(avail["row_count"]) == [2, 1]
        assert db.get_latest_date("AAPL") == date(2024, 1, 3)
        assert db.get_latest_date("MSFT") is None

        filtered = db.get_market_prices(
            tickers=["aapl"],
            start_date="2024-01-03",
            end_date="2024-01-03",
        )
        assert len(filtered) == 1
        assert filtered["close"].iloc[0] == 184.25

        actions = db.get_corporate_actions(tickers=["AAPL"])
        assert len(actions) == 1
        assert actions["dividend_amount"].iloc[0] == 0.24
        assert pd.isna(actions["stock_split_ratio"].iloc[0])
