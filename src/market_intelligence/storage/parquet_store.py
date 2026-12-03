"""Parquet storage helpers for raw, curated, corporate-action, and quarantine layers."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd

from market_intelligence.validation.market_data_validation import (
    CORPORATE_ACTION_COLUMNS,
    CURATED_PRICE_COLUMNS,
    QUARANTINE_PRICE_COLUMNS,
    normalize_date_series,
    normalize_ticker_symbol,
)

RAW_PRICE_COLUMNS: tuple[str, ...] = (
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
)


def _atomic_write_parquet(df: pd.DataFrame, path: Path) -> Path:
    """Write a DataFrame to Parquet using snappy compression via a temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".parquet.tmp")
    df.to_parquet(tmp_path, engine="pyarrow", compression="snappy", index=False)
    os.replace(tmp_path, path)
    return path


def _filter_df(
    df: pd.DataFrame,
    *,
    ticker_col: str = "ticker",
    date_col: str = "date",
    tickers: list[str] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    if df.empty:
        return df
    out = df
    if tickers:
        normalized = {normalize_ticker_symbol(t) for t in tickers}
        out = out[out[ticker_col].isin(normalized)]
    if start_date is not None:
        out = out[out[date_col] >= start_date]
    if end_date is not None:
        out = out[out[date_col] <= end_date]
    return out.reset_index(drop=True)


def upsert_dataframe(
    existing: pd.DataFrame,
    incoming: pd.DataFrame,
    *,
    key_cols: list[str],
    sort_cols: list[str],
) -> pd.DataFrame:
    """Deterministically merge ``incoming`` into ``existing`` by ``key_cols``."""
    if existing.empty and incoming.empty:
        return incoming.copy()
    if existing.empty:
        combined = incoming.copy()
    elif incoming.empty:
        combined = existing.copy()
    else:
        combined = pd.concat([existing, incoming], ignore_index=True)

    order_cols = [*key_cols]
    if "retrieved_at" in combined.columns and "retrieved_at" not in order_cols:
        order_cols.append("retrieved_at")

    combined = combined.sort_values(by=order_cols, kind="mergesort")
    combined = combined.drop_duplicates(subset=key_cols, keep="last")
    combined = combined.sort_values(by=sort_cols, kind="mergesort").reset_index(drop=True)
    return combined


class ParquetMarketStore:
    """Manages Layer 1 (raw) and Layer 2 (curated & quarantine) Parquet datasets."""

    def __init__(self, data_dir: Path = Path("data")) -> None:
        self.data_dir = Path(data_dir)
        self.raw_prices_dir = self.data_dir / "raw" / "yfinance" / "prices"
        self.raw_actions_dir = self.data_dir / "raw" / "yfinance" / "corporate_actions"
        self.curated_prices_path = (
            self.data_dir / "curated" / "market_prices" / "market_prices.parquet"
        )
        self.curated_actions_path = (
            self.data_dir / "curated" / "corporate_actions" / "corporate_actions.parquet"
        )
        self.quarantine_prices_path = (
            self.data_dir / "curated" / "quarantine" / "invalid_market_prices.parquet"
        )

    def raw_price_path(self, ticker: str) -> Path:
        return self.raw_prices_dir / f"{normalize_ticker_symbol(ticker)}.parquet"

    def raw_actions_path(self, ticker: str) -> Path:
        return self.raw_actions_dir / f"{normalize_ticker_symbol(ticker)}.parquet"

    def write_raw_prices(self, ticker: str, df: pd.DataFrame) -> Path:
        """Upsert raw source price observations for a single ticker."""
        norm_ticker = normalize_ticker_symbol(ticker)
        path = self.raw_price_path(norm_ticker)
        existing = self.read_raw_prices(norm_ticker)
        incoming = df.copy()
        if not incoming.empty:
            incoming["date"] = normalize_date_series(incoming["date"])
            incoming["ticker"] = norm_ticker
            incoming = incoming[[c for c in RAW_PRICE_COLUMNS if c in incoming.columns]]
        merged = upsert_dataframe(
            existing,
            incoming,
            key_cols=["ticker", "date"],
            sort_cols=["date"],
        )
        return _atomic_write_parquet(merged, path)

    def read_raw_prices(self, ticker: str) -> pd.DataFrame:
        path = self.raw_price_path(ticker)
        if not path.exists():
            return pd.DataFrame(columns=list(RAW_PRICE_COLUMNS))
        df = pd.read_parquet(path)
        if not df.empty:
            df["date"] = normalize_date_series(df["date"])
        return df

    def write_raw_corporate_actions(self, ticker: str, df: pd.DataFrame) -> Path:
        """Upsert raw corporate-action events for a single ticker."""
        norm_ticker = normalize_ticker_symbol(ticker)
        path = self.raw_actions_path(norm_ticker)
        existing = self.read_raw_corporate_actions(norm_ticker)
        incoming = df.copy()
        if not incoming.empty:
            incoming["effective_date"] = normalize_date_series(incoming["effective_date"])
            incoming["ticker"] = norm_ticker
            incoming = incoming[list(CORPORATE_ACTION_COLUMNS)]
        else:
            incoming = pd.DataFrame(columns=list(CORPORATE_ACTION_COLUMNS))
        merged = upsert_dataframe(
            existing,
            incoming,
            key_cols=["ticker", "effective_date"],
            sort_cols=["effective_date"],
        )
        return _atomic_write_parquet(merged, path)

    def read_raw_corporate_actions(self, ticker: str) -> pd.DataFrame:
        path = self.raw_actions_path(ticker)
        if not path.exists():
            return pd.DataFrame(columns=list(CORPORATE_ACTION_COLUMNS))
        df = pd.read_parquet(path)
        if not df.empty:
            df["effective_date"] = normalize_date_series(df["effective_date"])
        return df

    def upsert_curated_prices(self, df: pd.DataFrame) -> Path:
        """Upsert validated curated market prices into the Layer 2 Parquet store."""
        existing = self.read_curated_prices()
        incoming = df.copy()
        if not incoming.empty:
            incoming["date"] = normalize_date_series(incoming["date"])
            incoming = incoming[list(CURATED_PRICE_COLUMNS)]
        else:
            incoming = pd.DataFrame(columns=list(CURATED_PRICE_COLUMNS))

        merged = upsert_dataframe(
            existing,
            incoming,
            key_cols=["ticker", "date"],
            sort_cols=["ticker", "date"],
        )
        if merged.empty:
            merged = self._empty_curated_prices()
        else:
            for col in ("open", "high", "low", "close", "adj_close"):
                merged[col] = merged[col].astype("float64")
            merged["volume"] = merged["volume"].astype("int64")
            merged["ticker"] = merged["ticker"].astype("string")
            merged["source"] = merged["source"].astype("string")
            merged["retrieved_at"] = merged["retrieved_at"].astype("string")
        return _atomic_write_parquet(merged, self.curated_prices_path)

    def read_curated_prices(
        self,
        tickers: list[str] | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> pd.DataFrame:
        if not self.curated_prices_path.exists():
            return self._empty_curated_prices()
        df = pd.read_parquet(self.curated_prices_path)
        if not df.empty:
            df["date"] = normalize_date_series(df["date"])
        return _filter_df(df, tickers=tickers, start_date=start_date, end_date=end_date)

    def upsert_curated_corporate_actions(self, df: pd.DataFrame) -> Path:
        """Upsert corporate actions into Layer 2 Parquet without fabricating zero events."""
        existing = self.read_curated_corporate_actions()
        incoming = df.copy()
        if not incoming.empty:
            incoming["effective_date"] = normalize_date_series(incoming["effective_date"])
            incoming = incoming[list(CORPORATE_ACTION_COLUMNS)]
        else:
            incoming = self._empty_corporate_actions()

        merged = upsert_dataframe(
            existing,
            incoming,
            key_cols=["ticker", "effective_date"],
            sort_cols=["ticker", "effective_date"],
        )
        if merged.empty:
            merged = self._empty_corporate_actions()
        else:
            merged["dividend_amount"] = pd.to_numeric(
                merged["dividend_amount"], errors="coerce"
            ).astype("float64")
            merged["stock_split_ratio"] = pd.to_numeric(
                merged["stock_split_ratio"], errors="coerce"
            ).astype("float64")
            merged["ticker"] = merged["ticker"].astype("string")
            merged["source"] = merged["source"].astype("string")
            merged["retrieved_at"] = merged["retrieved_at"].astype("string")
        return _atomic_write_parquet(merged, self.curated_actions_path)

    def read_curated_corporate_actions(
        self,
        tickers: list[str] | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> pd.DataFrame:
        if not self.curated_actions_path.exists():
            return self._empty_corporate_actions()
        df = pd.read_parquet(self.curated_actions_path)
        if not df.empty:
            df["effective_date"] = normalize_date_series(df["effective_date"])
        return _filter_df(
            df,
            date_col="effective_date",
            tickers=tickers,
            start_date=start_date,
            end_date=end_date,
        )

    def write_quarantined_prices(self, df: pd.DataFrame) -> Path:
        """Persist quarantined invalid records with explicit validation reasons."""
        existing = self.read_quarantined_prices()
        incoming = df.copy()
        if incoming.empty:
            out = existing if not existing.empty else self._empty_quarantine_prices()
        elif existing.empty:
            out = incoming[list(QUARANTINE_PRICE_COLUMNS)].copy()
        else:
            out = pd.concat([existing, incoming[list(QUARANTINE_PRICE_COLUMNS)]], ignore_index=True)
            out = out.drop_duplicates().reset_index(drop=True)

        if not out.empty:
            for col in ("open", "high", "low", "close", "adj_close", "volume"):
                out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
            for col in ("ticker", "source", "retrieved_at", "validation_reason"):
                out[col] = out[col].astype("string")
        return _atomic_write_parquet(out, self.quarantine_prices_path)

    def read_quarantined_prices(self) -> pd.DataFrame:
        if not self.quarantine_prices_path.exists():
            return self._empty_quarantine_prices()
        return pd.read_parquet(self.quarantine_prices_path)

    def get_latest_curated_date(self, ticker: str) -> date | None:
        df = self.read_curated_prices(tickers=[ticker])
        if df.empty:
            return None
        return max(df["date"])

    @staticmethod
    def _empty_curated_prices() -> pd.DataFrame:
        return pd.DataFrame(
            {
                "date": pd.Series(dtype="object"),
                "ticker": pd.Series(dtype="string"),
                "open": pd.Series(dtype="float64"),
                "high": pd.Series(dtype="float64"),
                "low": pd.Series(dtype="float64"),
                "close": pd.Series(dtype="float64"),
                "adj_close": pd.Series(dtype="float64"),
                "volume": pd.Series(dtype="int64"),
                "source": pd.Series(dtype="string"),
                "retrieved_at": pd.Series(dtype="string"),
            }
        )

    @staticmethod
    def _empty_corporate_actions() -> pd.DataFrame:
        return pd.DataFrame(
            {
                "ticker": pd.Series(dtype="string"),
                "effective_date": pd.Series(dtype="object"),
                "dividend_amount": pd.Series(dtype="float64"),
                "stock_split_ratio": pd.Series(dtype="float64"),
                "source": pd.Series(dtype="string"),
                "retrieved_at": pd.Series(dtype="string"),
            }
        )

    @staticmethod
    def _empty_quarantine_prices() -> pd.DataFrame:
        return pd.DataFrame(
            {
                "date": pd.Series(dtype="object"),
                "ticker": pd.Series(dtype="string"),
                "open": pd.Series(dtype="float64"),
                "high": pd.Series(dtype="float64"),
                "low": pd.Series(dtype="float64"),
                "close": pd.Series(dtype="float64"),
                "adj_close": pd.Series(dtype="float64"),
                "volume": pd.Series(dtype="float64"),
                "source": pd.Series(dtype="string"),
                "retrieved_at": pd.Series(dtype="string"),
                "validation_reason": pd.Series(dtype="string"),
            }
        )
