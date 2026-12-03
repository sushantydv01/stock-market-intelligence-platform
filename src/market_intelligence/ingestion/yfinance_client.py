"""Yahoo Finance client and response normalization utilities."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import yfinance as yf

from market_intelligence.validation.market_data_validation import (
    CORPORATE_ACTION_COLUMNS,
    normalize_date_series,
    normalize_ticker_symbol,
)


def normalize_tickers(tickers: Iterable[str]) -> list[str]:
    """Normalize and deduplicate an iterable of ticker symbols preserving order."""
    seen: set[str] = set()
    normalized: list[str] = []
    for raw in tickers:
        sym = normalize_ticker_symbol(raw)
        if sym not in seen:
            seen.add(sym)
            normalized.append(sym)
    if not normalized:
        raise ValueError("At least one ticker symbol must be provided.")
    return normalized


def _extract_ticker_columns(raw_df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Safely extract a single-ticker view from single-level or MultiIndex yfinance data."""
    if raw_df.empty:
        return raw_df.copy()

    norm_ticker = normalize_ticker_symbol(ticker)
    work = raw_df.copy()

    if isinstance(work.columns, pd.MultiIndex):
        matched = False
        for level_idx in range(work.columns.nlevels):
            level_vals = [str(v).strip().upper() for v in work.columns.get_level_values(level_idx)]
            if norm_ticker in level_vals:
                # Find the exact original label matching norm_ticker
                orig_labels = work.columns.get_level_values(level_idx)
                exact_label = next(
                    lbl for lbl in orig_labels if str(lbl).strip().upper() == norm_ticker
                )
                work = work.xs(exact_label, axis=1, level=level_idx)
                matched = True
                break
        if not matched:
            raise ValueError(f"Ticker '{norm_ticker}' not found in MultiIndex columns.")

        # Flatten any remaining MultiIndex levels if input had >2 levels.
        if isinstance(work.columns, pd.MultiIndex):
            work.columns = [
                "_".join(str(part) for part in col if str(part) != "").strip()
                for col in work.columns.to_flat_index()
            ]

    work.columns = [str(col).strip().lower().replace(" ", "_") for col in work.columns]
    return work


def extract_corporate_actions(
    normalized_prices: pd.DataFrame,
    *,
    ticker: str,
    source: str = "yfinance",
    retrieved_at: str | None = None,
) -> pd.DataFrame:
    """Extract dividend and split events as first-class records without zero fabrication."""
    norm_ticker = normalize_ticker_symbol(ticker)
    ts = retrieved_at or datetime.now(tz=UTC).isoformat()

    if normalized_prices.empty:
        return pd.DataFrame(columns=list(CORPORATE_ACTION_COLUMNS))

    has_div = "dividends" in normalized_prices.columns
    has_split = "stock_splits" in normalized_prices.columns
    if not has_div and not has_split:
        return pd.DataFrame(columns=list(CORPORATE_ACTION_COLUMNS))

    div_series = (
        pd.to_numeric(normalized_prices["dividends"], errors="coerce")
        if has_div
        else pd.Series(np.nan, index=normalized_prices.index, dtype="float64")
    )
    split_series = (
        pd.to_numeric(normalized_prices["stock_splits"], errors="coerce")
        if has_split
        else pd.Series(np.nan, index=normalized_prices.index, dtype="float64")
    )

    event_mask = (div_series > 0) | (split_series > 0)
    if not event_mask.any():
        return pd.DataFrame(columns=list(CORPORATE_ACTION_COLUMNS))

    dates = normalize_date_series(normalized_prices.loc[event_mask, "date"])
    div_vals = div_series.loc[event_mask].where(div_series.loc[event_mask] > 0, np.nan)
    split_vals = split_series.loc[event_mask].where(split_series.loc[event_mask] > 0, np.nan)

    events = pd.DataFrame(
        {
            "ticker": norm_ticker,
            "effective_date": dates.values,
            "dividend_amount": div_vals.astype("float64").values,
            "stock_split_ratio": split_vals.astype("float64").values,
            "source": source,
            "retrieved_at": ts,
        }
    )
    events = (
        events.dropna(subset=["effective_date"])
        .sort_values("effective_date", kind="mergesort")
        .reset_index(drop=True)
    )
    return events[list(CORPORATE_ACTION_COLUMNS)]


def normalize_yfinance_frame(
    raw_df: pd.DataFrame,
    *,
    ticker: str,
    source: str = "yfinance",
    retrieved_at: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Normalize a raw ``yfinance`` DataFrame into raw price and corporate-action tables."""
    norm_ticker = normalize_ticker_symbol(ticker)
    ts = retrieved_at or datetime.now(tz=UTC).isoformat()

    work = _extract_ticker_columns(raw_df, norm_ticker)
    if work.empty:
        empty_prices = pd.DataFrame(
            columns=[
                "date",
                "ticker",
                "open",
                "high",
                "low",
                "close",
                "adj_close",
                "volume",
                "dividends",
                "stock_splits",
                "source",
                "retrieved_at",
            ]
        )
        return empty_prices, pd.DataFrame(columns=list(CORPORATE_ACTION_COLUMNS))

    # Bring Date index out into a column if present as index.
    if "date" not in work.columns:
        work = work.reset_index()
        first_col = work.columns[0]
        if first_col in ("index", "date", "datetime", "Date", "Datetime"):
            work = work.rename(columns={first_col: "date"})
        elif str(first_col).lower().startswith("date"):
            work = work.rename(columns={first_col: "date"})
        else:
            work = work.rename(columns={first_col: "date"})

    work.columns = [str(col).strip().lower().replace(" ", "_") for col in work.columns]
    work["date"] = normalize_date_series(work["date"])
    work["ticker"] = norm_ticker
    work["source"] = source
    work["retrieved_at"] = ts

    for optional_col in ("dividends", "stock_splits"):
        if optional_col not in work.columns:
            work[optional_col] = np.nan

    expected_cols = [
        "date",
        "ticker",
        "open",
        "high",
        "low",
        "close",
        "adj_close",
        "volume",
        "dividends",
        "stock_splits",
        "source",
        "retrieved_at",
    ]
    for col in expected_cols:
        if col not in work.columns:
            work[col] = np.nan

    prices_df = work[expected_cols].reset_index(drop=True)
    actions_df = extract_corporate_actions(
        prices_df,
        ticker=norm_ticker,
        source=source,
        retrieved_at=ts,
    )
    return prices_df, actions_df


class YFinanceClient:
    """Sequential Yahoo Finance market data client with conservative retry/backoff."""

    def __init__(
        self,
        *,
        max_retries: int = 3,
        backoff_seconds: float = 1.5,
        download_fn: Callable[..., pd.DataFrame] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.max_retries = max(1, max_retries)
        self.backoff_seconds = max(0.0, backoff_seconds)
        self._download_fn = download_fn or yf.download
        self._sleep_fn = sleep_fn

    def fetch_ticker_history(
        self,
        ticker: str,
        *,
        start_date: date | str | None = None,
        end_date: date | str | None = None,
        period: str | None = "10y",
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Download and normalize daily OHLCV, adjusted close, and corporate actions."""
        norm_ticker = normalize_ticker_symbol(ticker)
        kwargs: dict[str, object] = {
            "tickers": norm_ticker,
            "interval": "1d",
            "auto_adjust": False,
            "actions": True,
            "threads": False,
            "progress": False,
        }
        if start_date is not None:
            kwargs["start"] = str(start_date)
            if end_date is not None:
                kwargs["end"] = str(end_date)
        else:
            kwargs["period"] = period or "10y"

        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                raw_df = self._download_fn(**kwargs)
                if raw_df is None or raw_df.empty:
                    raise ValueError(f"No data returned from yfinance for '{norm_ticker}'.")
                retrieved_at = datetime.now(tz=UTC).isoformat()
                return normalize_yfinance_frame(
                    raw_df,
                    ticker=norm_ticker,
                    source="yfinance",
                    retrieved_at=retrieved_at,
                )
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt < self.max_retries and self.backoff_seconds > 0:
                    self._sleep_fn(self.backoff_seconds * attempt)

        raise RuntimeError(
            f"Failed to fetch data for '{norm_ticker}' after {self.max_retries} attempts: "
            f"{last_exc}"
        ) from last_exc
