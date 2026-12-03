"""End-to-end 3-layer market data ingestion, validation, and storage pipeline."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

from market_intelligence.ingestion.yfinance_client import YFinanceClient, normalize_tickers
from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore
from market_intelligence.validation.market_data_validation import (
    date_bounds_from_series,
    validate_market_prices,
)
from market_intelligence.validation.validation_report import (
    PipelineValidationReport,
    TickerValidationSummary,
    write_validation_report,
)

DEFAULT_TICKERS: tuple[str, ...] = ("AAPL", "MSFT", "SPY")


class MarketDataPipeline:
    """Orchestrates raw ingestion, validation, curated Parquet, and DuckDB registration."""

    def __init__(
        self,
        *,
        data_dir: Path = Path("data"),
        client: YFinanceClient | None = None,
        parquet_store: ParquetMarketStore | None = None,
        duckdb_store: DuckDBMarketStore | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.client = client or YFinanceClient()
        self.parquet_store = parquet_store or ParquetMarketStore(data_dir=self.data_dir)
        self.duckdb_store = duckdb_store or DuckDBMarketStore(
            db_path=self.data_dir / "market_intelligence.duckdb",
            parquet_store=self.parquet_store,
        )

    def run(
        self,
        tickers: Iterable[str] = DEFAULT_TICKERS,
        *,
        mode: Literal["full", "incremental"] = "incremental",
        period: str = "10y",
        start_date: date | str | None = None,
        end_date: date | str | None = None,
        overlap_days: int = 7,
        report_json_path: Path | None = None,
        report_summary_path: Path | None = None,
    ) -> PipelineValidationReport:
        """Execute sequential ingestion, validation, persistence, and DuckDB sync."""
        norm_tickers = normalize_tickers(tickers)
        now_utc = datetime.now(tz=UTC)
        run_id = now_utc.strftime("%Y%m%dT%H%M%SZ")
        summaries: list[TickerValidationSummary] = []

        total_batch_raw = 0
        total_batch_invalid = 0

        for ticker in norm_tickers:
            fetch_start = start_date
            fetch_end = end_date
            fetch_period: str | None = period

            if mode == "incremental" and fetch_start is None:
                latest_existing = self.parquet_store.get_latest_curated_date(ticker)
                if latest_existing is not None:
                    fetch_start = latest_existing - timedelta(days=max(0, overlap_days))
                    if fetch_end is None:
                        fetch_end = date.today() + timedelta(days=1)
                    fetch_period = None

            try:
                raw_prices, raw_actions = self.client.fetch_ticker_history(
                    ticker,
                    start_date=fetch_start,
                    end_date=fetch_end,
                    period=fetch_period,
                )
            except Exception as exc:  # noqa: BLE001
                existing_curated = self.parquet_store.read_curated_prices(tickers=[ticker])
                existing_actions = self.parquet_store.read_curated_corporate_actions(
                    tickers=[ticker]
                )
                earliest_d, latest_d = date_bounds_from_series(existing_curated["date"])
                summaries.append(
                    TickerValidationSummary(
                        ticker=ticker,
                        ingestion_status="failed",
                        raw_row_count=0,
                        accepted_row_count=len(existing_curated),
                        invalid_row_count=0,
                        earliest_date=earliest_d,
                        latest_date=latest_d,
                        corporate_action_count=len(existing_actions),
                        error_message=str(exc),
                    )
                )
                continue

            # Layer 1: Persist raw observations and corporate actions for auditing.
            self.parquet_store.write_raw_prices(ticker, raw_prices)
            self.parquet_store.write_raw_corporate_actions(ticker, raw_actions)

            # Layer 2: Validate, separate invalid records, and upsert accepted records.
            validation = validate_market_prices(raw_prices)
            total_batch_raw += validation.raw_row_count
            total_batch_invalid += len(validation.rejected)

            if not validation.accepted.empty:
                self.parquet_store.upsert_curated_prices(validation.accepted)
            if not raw_actions.empty:
                self.parquet_store.upsert_curated_corporate_actions(raw_actions)
            if not validation.rejected.empty:
                self.parquet_store.write_quarantined_prices(validation.rejected)

            curated_ticker = self.parquet_store.read_curated_prices(tickers=[ticker])
            curated_actions_ticker = self.parquet_store.read_curated_corporate_actions(
                tickers=[ticker]
            )
            earliest_d, latest_d = date_bounds_from_series(curated_ticker["date"])

            status: Literal["success", "partial"] = (
                "partial" if not validation.rejected.empty else "success"
            )
            summaries.append(
                TickerValidationSummary(
                    ticker=ticker,
                    ingestion_status=status,
                    raw_row_count=validation.raw_row_count,
                    accepted_row_count=len(curated_ticker),
                    invalid_row_count=len(validation.rejected),
                    earliest_date=earliest_d,
                    latest_date=latest_d,
                    duplicate_count=validation.duplicate_count,
                    missing_required_fields=validation.missing_required_fields,
                    invalid_numeric_values=validation.invalid_numeric_values,
                    invalid_ohlc_relationships=validation.invalid_ohlc_relationships,
                    missing_or_invalid_adj_close=validation.missing_or_invalid_adj_close,
                    corporate_action_count=len(curated_actions_ticker),
                    unobserved_weekdays_count=validation.unobserved_weekdays_count,
                )
            )

        # Layer 3: Register / refresh DuckDB analytical views over curated Parquet.
        with self.duckdb_store as db:
            db.register_views()

        all_curated = self.parquet_store.read_curated_prices()
        all_actions = self.parquet_store.read_curated_corporate_actions()
        all_quarantine = self.parquet_store.read_quarantined_prices()

        failed_count = sum(1 for s in summaries if s.ingestion_status == "failed")
        if failed_count == 0:
            overall_status: Literal["success", "partial_failure", "failed"] = "success"
        elif failed_count == len(summaries):
            overall_status = "failed"
        else:
            overall_status = "partial_failure"

        report = PipelineValidationReport(
            run_id=run_id,
            generated_at=now_utc.isoformat(),
            source="yfinance",
            mode=mode,
            overall_status=overall_status,
            total_raw_records=total_batch_raw,
            total_curated_records=len(all_curated),
            total_invalid_records=len(all_quarantine),
            total_corporate_actions=len(all_actions),
            tickers=summaries,
        )

        if report_json_path is not None:
            write_validation_report(report, report_json_path, report_summary_path)

        return report
