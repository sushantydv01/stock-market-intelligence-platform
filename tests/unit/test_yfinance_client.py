"""Unit tests for yfinance client normalization, corporate actions, and retries."""

from __future__ import annotations

import pandas as pd
import pytest

from market_intelligence.ingestion.yfinance_client import (
    YFinanceClient,
    normalize_tickers,
    normalize_yfinance_frame,
)
from market_intelligence.validation.market_data_validation import (
    normalize_date_series,
    normalize_ticker_symbol,
)


def test_normalize_ticker_symbol_and_list() -> None:
    assert normalize_ticker_symbol(" aapl ") == "AAPL"
    assert normalize_tickers([" aapl", "MSFT ", "AAPL", "spy"]) == ["AAPL", "MSFT", "SPY"]
    with pytest.raises(ValueError):
        normalize_ticker_symbol("   ")
    with pytest.raises(ValueError):
        normalize_tickers([])


def test_normalize_date_series_handles_tz_aware_and_strings() -> None:
    s = pd.Series(
        [
            pd.Timestamp("2024-01-02 00:00:00-05:00"),
            "2024-01-03",
        ]
    )
    normalized = normalize_date_series(s)
    assert [str(d) for d in normalized] == ["2024-01-02", "2024-01-03"]


def test_normalize_single_ticker_flat_frame_and_corporate_actions() -> None:
    idx = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    raw = pd.DataFrame(
        {
            "Open": [100.0, 102.0, 51.0],
            "High": [103.0, 104.0, 52.0],
            "Low": [99.0, 101.0, 50.0],
            "Close": [102.0, 103.0, 51.5],
            "Adj Close": [99.5, 101.0, 51.5],
            "Volume": [1000, 1200, 2400],
            "Dividends": [0.0, 0.25, 0.0],
            "Stock Splits": [0.0, 0.0, 2.0],
        },
        index=idx,
    )
    raw.index.name = "Date"

    prices, actions = normalize_yfinance_frame(
        raw, ticker="aapl", retrieved_at="2024-01-05T00:00:00Z"
    )

    assert len(prices) == 3
    assert list(prices["ticker"].unique()) == ["AAPL"]
    assert prices["close"].tolist() == [102.0, 103.0, 51.5]
    assert prices["adj_close"].tolist() == [99.5, 101.0, 51.5]

    assert len(actions) == 2
    # Dividend-only day must NOT have a fabricated 0.0 split ratio
    assert actions.loc[0, "dividend_amount"] == pytest.approx(0.25)
    assert pd.isna(actions.loc[0, "stock_split_ratio"])
    # Split-only day must NOT have a fabricated 0.0 dividend
    assert pd.isna(actions.loc[1, "dividend_amount"])
    assert actions.loc[1, "stock_split_ratio"] == pytest.approx(2.0)


def test_normalize_multiindex_both_orientations() -> None:
    idx = pd.to_datetime(["2024-02-01", "2024-02-02"])
    idx.name = "Date"

    # (Metric, Ticker) orientation
    cols_metric_first = pd.MultiIndex.from_tuples(
        [
            ("Open", "MSFT"),
            ("High", "MSFT"),
            ("Low", "MSFT"),
            ("Close", "MSFT"),
            ("Adj Close", "MSFT"),
            ("Volume", "MSFT"),
        ]
    )
    df1 = pd.DataFrame(
        [[400.0, 405.0, 398.0, 403.0, 399.0, 5000], [403.0, 408.0, 401.0, 406.0, 402.0, 6000]],
        index=idx,
        columns=cols_metric_first,
    )
    p1, a1 = normalize_yfinance_frame(df1, ticker="MSFT")
    assert len(p1) == 2
    assert p1["adj_close"].tolist() == [399.0, 402.0]
    # Absent Dividends / Stock Splits columns must not fabricate zero corporate-action rows
    assert a1.empty

    # (Ticker, Metric) orientation
    cols_ticker_first = pd.MultiIndex.from_tuples(
        [
            ("SPY", "Open"),
            ("SPY", "High"),
            ("SPY", "Low"),
            ("SPY", "Close"),
            ("SPY", "Adj Close"),
            ("SPY", "Volume"),
        ]
    )
    df2 = pd.DataFrame(
        [[500.0, 502.0, 499.0, 501.0, 495.0, 7000], [501.0, 504.0, 500.0, 503.0, 497.0, 8000]],
        index=idx,
        columns=cols_ticker_first,
    )
    p2, _ = normalize_yfinance_frame(df2, ticker="SPY")
    assert len(p2) == 2
    assert list(p2["ticker"].unique()) == ["SPY"]


def test_yfinance_client_retries_and_raises_on_failure() -> None:
    calls = {"count": 0}
    sleeps: list[float] = []

    def flaky_download(**_kwargs: object) -> pd.DataFrame:
        calls["count"] += 1
        if calls["count"] < 2:
            raise ConnectionError("temporary network glitch")
        idx = pd.to_datetime(["2024-03-01"])
        idx.name = "Date"
        return pd.DataFrame(
            {
                "Open": [10.0],
                "High": [11.0],
                "Low": [9.5],
                "Close": [10.5],
                "Adj Close": [10.5],
                "Volume": [100],
            },
            index=idx,
        )

    client = YFinanceClient(
        max_retries=3,
        backoff_seconds=0.5,
        download_fn=flaky_download,
        sleep_fn=sleeps.append,
    )
    prices, _ = client.fetch_ticker_history("AAPL", period="5d")
    assert len(prices) == 1
    assert calls["count"] == 2
    assert sleeps == [0.5]

    def empty_download(**_kwargs: object) -> pd.DataFrame:
        return pd.DataFrame()

    failing_client = YFinanceClient(
        max_retries=2,
        backoff_seconds=0.1,
        download_fn=empty_download,
        sleep_fn=lambda _s: None,
    )
    with pytest.raises(RuntimeError, match="Failed to fetch data"):
        failing_client.fetch_ticker_history("BAD", period="5d")
