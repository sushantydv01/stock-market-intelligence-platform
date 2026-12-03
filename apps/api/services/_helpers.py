"""Shared validation and data-loading helpers for API services."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime

import pandas as pd
from apps.api.exceptions import InvalidRequestError, ResourceNotFoundError
from apps.api.schemas.common import clean_date_str
from apps.api.schemas.forecasting import ForecastEvaluationMetricItem

from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.validation.market_data_validation import normalize_ticker_symbol

_TICKER_RE = re.compile(r"^[A-Z0-9.\-^=]{1,15}$")


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


def validate_ticker(raw_ticker: str) -> str:
    """Normalize and validate ticker format, raising HTTP 400 on invalid syntax."""
    try:
        norm = normalize_ticker_symbol(raw_ticker)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
    if not _TICKER_RE.match(norm):
        raise InvalidRequestError(
            f"Invalid ticker symbol '{norm}'. "
            "Only alphanumeric, '.', '-', '^', '=' (1-15 chars) allowed."
        )
    return norm


def validate_date_range(
    start_date: date | None, end_date: date | None
) -> tuple[str | None, str | None]:
    """Ensure ``start_date <= end_date`` and return ISO strings."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise InvalidRequestError(
            "Invalid date range: start_date must be on or before end_date.",
        )
    return (
        start_date.isoformat() if start_date is not None else None,
        end_date.isoformat() if end_date is not None else None,
    )


def ensure_ticker_exists(store: DuckDBMarketStore, ticker: str) -> str:
    """Validate ticker syntax and verify presence in curated storage (404 if missing)."""
    norm = validate_ticker(ticker)
    avail = store.get_data_availability([norm])
    if avail.empty:
        raise ResourceNotFoundError(
            f"Ticker '{norm}' was not found in curated market data.",
        )
    return norm


def load_curated_prices_or_404(
    store: DuckDBMarketStore,
    ticker: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[str, pd.DataFrame]:
    """Validate ticker and date bounds, then load curated price rows."""
    start_iso, end_iso = validate_date_range(start_date, end_date)
    norm = ensure_ticker_exists(store, ticker)
    df = store.get_market_prices([norm], start_date=start_iso, end_date=end_iso)
    return norm, df


def map_forecast_metric_row(row: pd.Series) -> ForecastEvaluationMetricItem:
    """Convert a row of ``forecast_metrics.csv`` into a Pydantic schema item."""
    from apps.api.schemas.common import clean_float, clean_int

    return ForecastEvaluationMetricItem(
        ticker=str(row["ticker"]),
        model=str(row["model"]),
        split=str(row.get("split", "final_test")),
        train_obs=clean_int(row.get("train_obs")) or 0,
        test_obs=clean_int(row.get("test_obs")) or 0,
        purge_gap_sessions=clean_int(row.get("purge_gap_sessions")) or 0,
        train_end_date=clean_date_str(row.get("train_end_date")) or "",
        test_start_date=clean_date_str(row.get("test_start_date")) or "",
        test_end_date=clean_date_str(row.get("test_end_date")) or "",
        mae=clean_float(row.get("mae")),
        rmse=clean_float(row.get("rmse")),
        r2_oos=clean_float(row.get("r2_oos")),
        directional_accuracy=clean_float(row.get("directional_accuracy")),
        mean_prediction=clean_float(row.get("mean_prediction")),
        mean_realized=clean_float(row.get("mean_realized")),
        prediction_bias=clean_float(row.get("prediction_bias")),
        selected_ridge_alpha=clean_float(row.get("selected_ridge_alpha")),
        selected_rf_max_depth=clean_float(row.get("selected_rf_max_depth")),
    )
