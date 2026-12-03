"""Feature and 5-trading-day forward target generation pipeline with Parquet & DuckDB storage."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from market_intelligence.analytics.returns import prepare_price_series
from market_intelligence.features.benchmark_features import compute_benchmark_features
from market_intelligence.features.returns_features import compute_return_features
from market_intelligence.features.technical_features import compute_technical_features
from market_intelligence.features.volatility_features import compute_volatility_features
from market_intelligence.features.volume_features import compute_volume_features
from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore
from market_intelligence.validation.market_data_validation import normalize_date_series

FEATURE_METADATA_COLUMNS: tuple[str, ...] = (
    "date",
    "ticker",
    "adj_close",
    "target_fwd_5d_return",
    "target_end_date",
    "feature_generated_at",
    "source_max_date",
)


def build_forward_return_target(
    df: pd.DataFrame,
    *,
    horizon: int = 5,
    price_col: str = "adj_close",
) -> pd.DataFrame:
    """Construct five-trading-session forward return ``P_{t+5}/P_t - 1`` per ticker.

    Strictly groups by ``ticker`` after sorting by ``date`` so target construction never
    crosses ticker boundaries. Observations without a complete future horizon receive
    ``NaN`` in ``target_fwd_5d_return`` and ``None`` in ``target_end_date``.
    """
    if horizon <= 0:
        raise ValueError("horizon must be positive.")
    if df.empty:
        return pd.DataFrame(columns=["date", "ticker", "target_fwd_5d_return", "target_end_date"])

    work = df[["date", "ticker", price_col]].copy()
    work["date"] = normalize_date_series(work["date"])
    work = work.sort_values(["ticker", "date"], kind="mergesort").reset_index(drop=True)
    work[price_col] = pd.to_numeric(work[price_col], errors="coerce").astype("float64")

    targets: list[pd.Series] = []
    end_dates: list[pd.Series] = []
    for _, grp in work.groupby("ticker", sort=False):
        p = grp[price_col].where(grp[price_col] > 0.0)
        fut_p = p.shift(-horizon)
        targets.append(fut_p / p - 1.0)
        end_dates.append(grp["date"].shift(-horizon))

    work["target_fwd_5d_return"] = pd.concat(targets).sort_index()
    work["target_end_date"] = pd.concat(end_dates).sort_index()
    return work[["date", "ticker", "target_fwd_5d_return", "target_end_date"]]


def build_feature_matrix(
    prices_df: pd.DataFrame,
    *,
    benchmark_ticker: str = "SPY",
    horizon: int = 5,
    generated_at: str | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Generate causal ML features (at <= t) and separate 5-day forward return target.

    Returns ``(feature_df, feature_columns)`` sorted by ``["ticker", "date"]``.
    """
    if prices_df.empty:
        return pd.DataFrame(), []

    work = prices_df.copy()
    work["date"] = normalize_date_series(work["date"])
    work = work.sort_values(["ticker", "date"], kind="mergesort").reset_index(drop=True)
    ts = generated_at or datetime.now(tz=UTC).isoformat()

    bench_sub = work[work["ticker"] == benchmark_ticker]
    if bench_sub.empty:
        raise ValueError(f"Benchmark ticker '{benchmark_ticker}' not found in prices_df.")
    bench_adj_series = prepare_price_series(bench_sub, price_col="adj_close")

    per_ticker_frames: list[pd.DataFrame] = []
    feature_cols: list[str] = []

    for ticker, grp in work.groupby("ticker", sort=True):
        grp_sorted = grp.sort_values("date", kind="mergesort").reset_index(drop=True)
        dt_index = pd.to_datetime(grp_sorted["date"])
        adj_series = pd.Series(
            pd.to_numeric(grp_sorted["adj_close"], errors="coerce").to_numpy(dtype="float64"),
            index=dt_index,
        )

        ret_f = compute_return_features(adj_series)
        vol_f = compute_volatility_features(adj_series)
        tech_f = compute_technical_features(adj_series)
        volm_f = compute_volume_features(grp_sorted.set_index(dt_index))
        bench_f = compute_benchmark_features(
            adj_series,
            bench_adj_series,
            is_benchmark=(str(ticker) == benchmark_ticker),
        )

        combined_f = pd.concat([ret_f, vol_f, tech_f, volm_f, bench_f], axis=1)
        if not feature_cols:
            feature_cols = list(combined_f.columns)

        combined_f.insert(0, "date", grp_sorted["date"].values)
        combined_f.insert(1, "ticker", str(ticker))
        combined_f.insert(2, "adj_close", adj_series.values)
        combined_f["feature_generated_at"] = ts
        combined_f["source_max_date"] = max(grp_sorted["date"])
        per_ticker_frames.append(combined_f.reset_index(drop=True))

    features_all = pd.concat(per_ticker_frames, ignore_index=True)

    # Target construction kept strictly separate from feature engineering.
    target_df = build_forward_return_target(work, horizon=horizon, price_col="adj_close")
    merged = pd.merge(
        features_all, target_df, on=["date", "ticker"], how="left", validate="one_to_one"
    )
    ordered_cols = [
        "date",
        "ticker",
        "adj_close",
        *feature_cols,
        "target_fwd_5d_return",
        "target_end_date",
        "feature_generated_at",
        "source_max_date",
    ]
    return merged[ordered_cols].sort_values(["ticker", "date"], kind="mergesort").reset_index(
        drop=True
    ), feature_cols


def generate_and_store_features(
    *,
    data_dir: Path = Path("data"),
    tickers: list[str] | None = None,
    benchmark_ticker: str = "SPY",
    horizon: int = 5,
) -> tuple[pd.DataFrame, list[str]]:
    """Load curated DuckDB prices, compute features & target, and persist Parquet/DuckDB."""
    data_dir = Path(data_dir)
    parquet_store = ParquetMarketStore(data_dir=data_dir)
    db_path = data_dir / "market_intelligence.duckdb"

    with DuckDBMarketStore(db_path=db_path, parquet_store=parquet_store) as db:
        db.register_views()
        prices_df = db.get_market_prices(tickers=tickers)

    feature_df, feature_cols = build_feature_matrix(
        prices_df,
        benchmark_ticker=benchmark_ticker,
        horizon=horizon,
    )

    out_path = data_dir / "features" / "market_features.parquet"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".parquet.tmp")
    feature_df.to_parquet(tmp_path, engine="pyarrow", compression="snappy", index=False)
    os.replace(tmp_path, out_path)

    with DuckDBMarketStore(db_path=db_path, parquet_store=parquet_store) as db:
        db.register_views()

    return feature_df, feature_cols
