"""CLI entrypoint for reproducing Milestone 3 quantitative research and EDA deliverables."""

from __future__ import annotations

import argparse
from pathlib import Path

from market_intelligence.research.eda_pipeline import run_eda_research


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run reproducible quantitative analytics and generate Milestone 3 EDA outputs."
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Root data directory containing DuckDB and reference Parquet (default: data).",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=Path("reports/eda"),
        help=(
            "Output directory for EDA tables, markdown reports, and charts (default: reports/eda)."
        ),
    )
    parser.add_argument(
        "--tickers",
        nargs="+",
        default=None,
        help="Optional ticker subset (default: all curated tickers in DuckDB).",
    )
    parser.add_argument(
        "--benchmark",
        default="SPY",
        help="Benchmark ticker symbol (default: SPY).",
    )
    parser.add_argument(
        "--refresh-rf",
        action="store_true",
        help="Force refresh of dynamic US Treasury risk-free yield (^IRX) via yfinance.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = run_eda_research(
        data_dir=args.data_dir,
        reports_dir=args.reports_dir,
        tickers=args.tickers,
        benchmark_ticker=args.benchmark,
        refresh_rf=args.refresh_rf,
    )
    print(
        f"EDA research complete for {result['tickers']} ({result['date_span']}). "
        f"Generated {result['charts_generated']} charts in {result['reports_dir']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
