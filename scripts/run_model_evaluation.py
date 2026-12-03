"""CLI entrypoint for Milestone 4 feature engineering, forecasting, anomalies, and regimes."""

from __future__ import annotations

import argparse
from pathlib import Path

from market_intelligence.research.model_evaluation import run_model_evaluation_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Milestone 4 ML forecasting, anomaly detection, and regime evaluation."
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--reports-dir", type=Path, default=Path("reports/model_evaluation"))
    parser.add_argument("--tickers", nargs="+", default=None)
    parser.add_argument("--benchmark", default="SPY")
    parser.add_argument("--n-folds", type=int, default=4)
    parser.add_argument("--test-fraction", type=float, default=0.20)
    parser.add_argument("--purge-days", type=int, default=5)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = run_model_evaluation_pipeline(
        data_dir=args.data_dir,
        reports_dir=args.reports_dir,
        tickers=args.tickers,
        benchmark_ticker=args.benchmark,
        n_folds=args.n_folds,
        test_fraction=args.test_fraction,
        purge_days=args.purge_days,
    )
    print(
        f"Milestone 4 evaluation complete for {result['tickers']}: "
        f"{result['feature_count']} features, {result['feature_rows']} rows, "
        f"{result['anomalies_detected']} anomalies, {result['charts_generated']} charts "
        f"saved in {result['reports_dir']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
