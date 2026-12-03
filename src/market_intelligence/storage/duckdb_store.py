"""DuckDB analytical storage layer over curated Parquet market datasets."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from market_intelligence.storage.parquet_store import ParquetMarketStore
from market_intelligence.validation.market_data_validation import normalize_ticker_symbol


def _sql_quote(path: Path) -> str:
    return "'" + str(path.resolve()).replace("'", "''") + "'"


class DuckDBMarketStore:
    """Manages local DuckDB initialization, views over curated Parquet, and queries."""

    def __init__(
        self,
        db_path: Path = Path("data/market_intelligence.duckdb"),
        parquet_store: ParquetMarketStore | None = None,
        *,
        read_only: bool = False,
    ) -> None:
        self.db_path = Path(db_path)
        if not read_only:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.parquet_store = parquet_store or ParquetMarketStore(data_dir=self.db_path.parent)
        self.read_only = read_only
        self._conn: duckdb.DuckDBPyConnection | None = None

    def connect(self) -> duckdb.DuckDBPyConnection:
        if self._conn is None:
            self._conn = duckdb.connect(str(self.db_path), read_only=self.read_only)
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> DuckDBMarketStore:
        self.connect()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def register_views(self) -> None:
        """Create or replace analytical views backed by curated Parquet files."""
        conn = self.connect()

        if self.parquet_store.curated_prices_path.exists():
            conn.execute(
                f"""
                CREATE OR REPLACE VIEW curated_market_prices AS
                SELECT
                    CAST(date AS DATE) AS date,
                    CAST(ticker AS VARCHAR) AS ticker,
                    CAST(open AS DOUBLE) AS open,
                    CAST(high AS DOUBLE) AS high,
                    CAST(low AS DOUBLE) AS low,
                    CAST(close AS DOUBLE) AS close,
                    CAST(adj_close AS DOUBLE) AS adj_close,
                    CAST(volume AS BIGINT) AS volume,
                    CAST(source AS VARCHAR) AS source,
                    CAST(retrieved_at AS VARCHAR) AS retrieved_at
                FROM read_parquet({_sql_quote(self.parquet_store.curated_prices_path)})
                """
            )
        else:
            conn.execute(
                """
                CREATE OR REPLACE VIEW curated_market_prices AS
                SELECT
                    CAST(NULL AS DATE) AS date,
                    CAST(NULL AS VARCHAR) AS ticker,
                    CAST(NULL AS DOUBLE) AS open,
                    CAST(NULL AS DOUBLE) AS high,
                    CAST(NULL AS DOUBLE) AS low,
                    CAST(NULL AS DOUBLE) AS close,
                    CAST(NULL AS DOUBLE) AS adj_close,
                    CAST(NULL AS BIGINT) AS volume,
                    CAST(NULL AS VARCHAR) AS source,
                    CAST(NULL AS VARCHAR) AS retrieved_at
                WHERE FALSE
                """
            )

        if self.parquet_store.curated_actions_path.exists():
            conn.execute(
                f"""
                CREATE OR REPLACE VIEW curated_corporate_actions AS
                SELECT
                    CAST(ticker AS VARCHAR) AS ticker,
                    CAST(effective_date AS DATE) AS effective_date,
                    CAST(dividend_amount AS DOUBLE) AS dividend_amount,
                    CAST(stock_split_ratio AS DOUBLE) AS stock_split_ratio,
                    CAST(source AS VARCHAR) AS source,
                    CAST(retrieved_at AS VARCHAR) AS retrieved_at
                FROM read_parquet({_sql_quote(self.parquet_store.curated_actions_path)})
                """
            )
        else:
            conn.execute(
                """
                CREATE OR REPLACE VIEW curated_corporate_actions AS
                SELECT
                    CAST(NULL AS VARCHAR) AS ticker,
                    CAST(NULL AS DATE) AS effective_date,
                    CAST(NULL AS DOUBLE) AS dividend_amount,
                    CAST(NULL AS DOUBLE) AS stock_split_ratio,
                    CAST(NULL AS VARCHAR) AS source,
                    CAST(NULL AS VARCHAR) AS retrieved_at
                WHERE FALSE
                """
            )

        if self.parquet_store.quarantine_prices_path.exists():
            conn.execute(
                f"""
                CREATE OR REPLACE VIEW quarantined_market_prices AS
                SELECT *
                FROM read_parquet({_sql_quote(self.parquet_store.quarantine_prices_path)})
                """
            )
        else:
            conn.execute(
                """
                CREATE OR REPLACE VIEW quarantined_market_prices AS
                SELECT
                    CAST(NULL AS DATE) AS date,
                    CAST(NULL AS VARCHAR) AS ticker,
                    CAST(NULL AS DOUBLE) AS open,
                    CAST(NULL AS DOUBLE) AS high,
                    CAST(NULL AS DOUBLE) AS low,
                    CAST(NULL AS DOUBLE) AS close,
                    CAST(NULL AS DOUBLE) AS adj_close,
                    CAST(NULL AS DOUBLE) AS volume,
                    CAST(NULL AS VARCHAR) AS source,
                    CAST(NULL AS VARCHAR) AS retrieved_at,
                    CAST(NULL AS VARCHAR) AS validation_reason
                WHERE FALSE
                """
            )

        conn.execute(
            """
            CREATE OR REPLACE VIEW data_availability AS
            SELECT
                ticker,
                COUNT(*)::BIGINT AS row_count,
                MIN(date) AS earliest_date,
                MAX(date) AS latest_date
            FROM curated_market_prices
            GROUP BY ticker
            ORDER BY ticker
            """
        )

        rf_path = self.parquet_store.data_dir / "reference" / "risk_free_rates.parquet"
        if rf_path.exists():
            conn.execute(
                f"""
                CREATE OR REPLACE VIEW reference_risk_free_rates AS
                SELECT
                    CAST(date AS DATE) AS date,
                    CAST(observation_date AS DATE) AS observation_date,
                    CAST(series_id AS VARCHAR) AS series_id,
                    CAST(yield_pct AS DOUBLE) AS yield_pct,
                    CAST(annualized_rate AS DOUBLE) AS annualized_rate,
                    CAST(daily_rf_rate AS DOUBLE) AS daily_rf_rate,
                    CAST(units AS VARCHAR) AS units,
                    CAST(yield_convention AS VARCHAR) AS yield_convention,
                    CAST(source AS VARCHAR) AS source,
                    CAST(retrieved_at AS VARCHAR) AS retrieved_at
                FROM read_parquet({_sql_quote(rf_path)})
                """
            )
        else:
            conn.execute(
                """
                CREATE OR REPLACE VIEW reference_risk_free_rates AS
                SELECT
                    CAST(NULL AS DATE) AS date,
                    CAST(NULL AS DATE) AS observation_date,
                    CAST(NULL AS VARCHAR) AS series_id,
                    CAST(NULL AS DOUBLE) AS yield_pct,
                    CAST(NULL AS DOUBLE) AS annualized_rate,
                    CAST(NULL AS DOUBLE) AS daily_rf_rate,
                    CAST(NULL AS VARCHAR) AS units,
                    CAST(NULL AS VARCHAR) AS yield_convention,
                    CAST(NULL AS VARCHAR) AS source,
                    CAST(NULL AS VARCHAR) AS retrieved_at
                WHERE FALSE
                """
            )

        feat_path = self.parquet_store.data_dir / "features" / "market_features.parquet"
        if feat_path.exists():
            conn.execute(
                f"""
                CREATE OR REPLACE VIEW market_features AS
                SELECT *
                FROM read_parquet({_sql_quote(feat_path)})
                """
            )
        else:
            conn.execute(
                """
                CREATE OR REPLACE VIEW market_features AS
                SELECT
                    CAST(NULL AS DATE) AS date,
                    CAST(NULL AS VARCHAR) AS ticker,
                    CAST(NULL AS DOUBLE) AS target_fwd_5d_return
                WHERE FALSE
                """
            )

    def get_market_prices(
        self,
        tickers: list[str] | None = None,
        start_date: date | str | None = None,
        end_date: date | str | None = None,
    ) -> pd.DataFrame:
        """Query curated OHLCV and adjusted close prices filtered by ticker and date range."""
        conn = self.connect()
        clauses: list[str] = []
        params: list[object] = []

        if tickers:
            norm_tickers = [normalize_ticker_symbol(t) for t in tickers]
            placeholders = ", ".join(["?"] * len(norm_tickers))
            clauses.append(f"ticker IN ({placeholders})")
            params.extend(norm_tickers)
        if start_date is not None:
            clauses.append("date >= CAST(? AS DATE)")
            params.append(str(start_date))
        if end_date is not None:
            clauses.append("date <= CAST(? AS DATE)")
            params.append(str(end_date))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT date, ticker, open, high, low, close, adj_close, volume, source, retrieved_at
            FROM curated_market_prices
            {where_sql}
            ORDER BY ticker, date
        """
        return conn.execute(sql, params).fetchdf()

    def get_corporate_actions(
        self,
        tickers: list[str] | None = None,
        start_date: date | str | None = None,
        end_date: date | str | None = None,
    ) -> pd.DataFrame:
        """Query curated corporate actions filtered by ticker and effective date range."""
        conn = self.connect()
        clauses: list[str] = []
        params: list[object] = []

        if tickers:
            norm_tickers = [normalize_ticker_symbol(t) for t in tickers]
            placeholders = ", ".join(["?"] * len(norm_tickers))
            clauses.append(f"ticker IN ({placeholders})")
            params.extend(norm_tickers)
        if start_date is not None:
            clauses.append("effective_date >= CAST(? AS DATE)")
            params.append(str(start_date))
        if end_date is not None:
            clauses.append("effective_date <= CAST(? AS DATE)")
            params.append(str(end_date))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT
                ticker,
                effective_date,
                dividend_amount,
                stock_split_ratio,
                source,
                retrieved_at
            FROM curated_corporate_actions
            {where_sql}
            ORDER BY ticker, effective_date
        """
        return conn.execute(sql, params).fetchdf()

    def get_data_availability(self, tickers: list[str] | None = None) -> pd.DataFrame:
        """Return per-ticker row counts and min/max dates from ``data_availability``."""
        conn = self.connect()
        if not tickers:
            return conn.execute("SELECT * FROM data_availability ORDER BY ticker").fetchdf()
        norm_tickers = [normalize_ticker_symbol(t) for t in tickers]
        placeholders = ", ".join(["?"] * len(norm_tickers))
        sql = f"SELECT * FROM data_availability WHERE ticker IN ({placeholders}) ORDER BY ticker"
        return conn.execute(sql, norm_tickers).fetchdf()

    def get_latest_date(self, ticker: str) -> date | None:
        """Return the latest curated date available for a ticker, or ``None``."""
        df = self.get_data_availability([ticker])
        if df.empty:
            return None
        val = df["latest_date"].iloc[0]
        if pd.isna(val):
            return None
        return pd.Timestamp(val).date()

    def get_risk_free_rates(
        self,
        start_date: date | str | None = None,
        end_date: date | str | None = None,
    ) -> pd.DataFrame:
        """Query reference US Treasury risk-free yields ordered chronologically."""
        conn = self.connect()
        clauses: list[str] = []
        params: list[object] = []
        if start_date is not None:
            clauses.append("date >= CAST(? AS DATE)")
            params.append(str(start_date))
        if end_date is not None:
            clauses.append("date <= CAST(? AS DATE)")
            params.append(str(end_date))
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT
                date,
                observation_date,
                series_id,
                yield_pct,
                annualized_rate,
                daily_rf_rate,
                units,
                yield_convention,
                source,
                retrieved_at
            FROM reference_risk_free_rates
            {where_sql}
            ORDER BY date
        """
        return conn.execute(sql, params).fetchdf()

    def get_market_features(
        self,
        tickers: list[str] | None = None,
        start_date: date | str | None = None,
        end_date: date | str | None = None,
    ) -> pd.DataFrame:
        """Query generated feature and forward-target matrix ordered by ticker and date."""
        conn = self.connect()
        clauses: list[str] = []
        params: list[object] = []
        if tickers:
            norm_tickers = [normalize_ticker_symbol(t) for t in tickers]
            placeholders = ", ".join(["?"] * len(norm_tickers))
            clauses.append(f"ticker IN ({placeholders})")
            params.extend(norm_tickers)
        if start_date is not None:
            clauses.append("date >= CAST(? AS DATE)")
            params.append(str(start_date))
        if end_date is not None:
            clauses.append("date <= CAST(? AS DATE)")
            params.append(str(end_date))
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM market_features {where_sql} ORDER BY ticker, date"
        return conn.execute(sql, params).fetchdf()
