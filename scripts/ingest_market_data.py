"""CLI entrypoint for market data ingestion, validation, and DuckDB registration."""

from __future__ import annotations

import argparse
from pathlib import Path

from market_intelligence.ingestion.market_data_pipeline import DEFAULT_TICKERS, MarketDataPipeline
from market_intelligence.validation.validation_report import format_validation_summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ingest, validate, and store daily stock market data via yfinance."
    )
    parser.add_argument(
        "--tickers",
        nargs="+",
        default=list(DEFAULT_TICKERS),
        help="Ticker symbols to ingest (default: AAPL MSFT SPY).",
    )
    parser.add_argument(
        "--mode",
        choices=("full", "incremental"),
        default="incremental",
        help="Ingestion mode: full history or incremental refresh with overlap.",
    )
    parser.add_argument(
        "--period",
        default="10y",
        help="yfinance period for initial/full download (default: 10y).",
    )
    parser.add_argument(
        "--start-date",
        default=None,
        help="Optional explicit start date (YYYY-MM-DD).",
    )
    parser.add_argument(
        "--end-date",
        default=None,
        help="Optional explicit end date (YYYY-MM-DD).",
    )
    parser.add_argument(
        "--overlap-days",
        type=int,
        default=7,
        help="Calendar days overlap for incremental refreshes (default: 7).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Root data directory (default: data).",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=Path("reports/validation/latest_validation_report.json"),
        help="Path to write machine-readable JSON validation report.",
    )
    parser.add_argument(
        "--report-summary",
        type=Path,
        default=Path("reports/validation/latest_validation_summary.txt"),
        help="Path to write human-readable validation summary.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    pipeline = MarketDataPipeline(data_dir=args.data_dir)
    report = pipeline.run(
        tickers=args.tickers,
        mode=args.mode,
        period=args.period,
        start_date=args.start_date,
        end_date=args.end_date,
        overlap_days=args.overlap_days,
        report_json_path=args.report_json,
        report_summary_path=args.report_summary,
    )
    print(format_validation_summary(report))
    return 0 if report.overall_status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
