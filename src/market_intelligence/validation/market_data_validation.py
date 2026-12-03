"""Validation rules and normalization checks for market price and corporate action data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

REQUIRED_PRICE_COLUMNS: tuple[str, ...] = (
    "date",
    "ticker",
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
)

CURATED_PRICE_COLUMNS: tuple[str, ...] = (
    "date",
    "ticker",
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
    "source",
    "retrieved_at",
)

CORPORATE_ACTION_COLUMNS: tuple[str, ...] = (
    "ticker",
    "effective_date",
    "dividend_amount",
    "stock_split_ratio",
    "source",
    "retrieved_at",
)

QUARANTINE_PRICE_COLUMNS: tuple[str, ...] = (
    *CURATED_PRICE_COLUMNS,
    "validation_reason",
)


@dataclass(frozen=True)
class PriceValidationResult:
    """Structured result of market price validation."""

    accepted: pd.DataFrame
    rejected: pd.DataFrame
    raw_row_count: int
    duplicate_count: int
    missing_required_fields: int
    invalid_numeric_values: int
    invalid_ohlc_relationships: int
    missing_or_invalid_adj_close: int
    unobserved_weekdays_count: int


def normalize_ticker_symbol(ticker: str) -> str:
    """Normalize a single ticker symbol to uppercase stripped form."""
    if not isinstance(ticker, str):
        raise ValueError(f"Ticker must be a string, got {type(ticker).__name__}.")
    cleaned = ticker.strip().upper()
    if not cleaned:
        raise ValueError("Ticker symbol cannot be empty or whitespace.")
    return cleaned


def _coerce_single_date(value: object) -> date | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, date) and not isinstance(value, pd.Timestamp):
        return value
    try:
        ts = pd.Timestamp(value)
        if pd.isna(ts):
            return None
        return ts.date()
    except (ValueError, TypeError):
        return None


def normalize_date_series(series: pd.Series) -> pd.Series:
    """Normalize a Series of date-like values to timezone-naive Python ``date`` objects."""
    if series.empty:
        return pd.Series([], index=series.index, dtype="object")
    try:
        parsed = pd.to_datetime(series, errors="coerce", utc=False)
        if getattr(parsed.dt, "tz", None) is not None:
            parsed = parsed.dt.tz_localize(None)
        return parsed.dt.date
    except (ValueError, TypeError):
        return pd.Series(
            [_coerce_single_date(v) for v in series],
            index=series.index,
            dtype="object",
        )


def count_unobserved_weekdays(dates: pd.Series) -> int:
    """Count weekdays (Mon-Fri) between min and max dates absent from observations.

    This is an informational completeness diagnostic only; US market holidays fall on
    weekdays and are not treated as data errors.
    """
    valid_dates = pd.to_datetime(dates, errors="coerce").dropna()
    if valid_dates.empty:
        return 0
    start = valid_dates.min().normalize()
    end = valid_dates.max().normalize()
    if start >= end:
        return 0
    all_weekdays = pd.bdate_range(start=start, end=end)
    observed = pd.DatetimeIndex(valid_dates.dt.normalize().unique())
    return int(len(all_weekdays.difference(observed)))


def validate_market_prices(df: pd.DataFrame) -> PriceValidationResult:
    """Validate normalized market price observations and separate invalid rows.

    Invalid records are placed into ``rejected`` with explicit ``validation_reason``
    descriptions rather than being silently dropped. Duplicate ``(ticker, date)``
    records are counted and deduplicated deterministically, keeping the latest
    observation by ``retrieved_at`` (or row order if equal).
    """
    if df.empty:
        return PriceValidationResult(
            accepted=pd.DataFrame(columns=list(CURATED_PRICE_COLUMNS)),
            rejected=pd.DataFrame(columns=list(QUARANTINE_PRICE_COLUMNS)),
            raw_row_count=0,
            duplicate_count=0,
            missing_required_fields=0,
            invalid_numeric_values=0,
            invalid_ohlc_relationships=0,
            missing_or_invalid_adj_close=0,
            unobserved_weekdays_count=0,
        )

    missing_cols = [col for col in REQUIRED_PRICE_COLUMNS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns for validation: {missing_cols}")

    work = df.copy()
    raw_row_count = len(work)

    if "source" not in work.columns:
        work["source"] = "unknown"
    if "retrieved_at" not in work.columns:
        work["retrieved_at"] = pd.Timestamp.now(tz="UTC").isoformat()

    work["ticker"] = work["ticker"].astype("string").str.strip().str.upper()
    work["date"] = normalize_date_series(work["date"])

    # Convert numeric columns cleanly while keeping invalid parses as NaN for reporting.
    float_cols = ("open", "high", "low", "close", "adj_close")
    for col in float_cols:
        work[col] = pd.to_numeric(work[col], errors="coerce").astype("float64")
    work["volume_num"] = pd.to_numeric(work["volume"], errors="coerce").astype("float64")

    # Sort deterministically before duplicate detection so the latest retrieval wins.
    work = work.sort_values(
        by=["ticker", "date", "retrieved_at"],
        kind="mergesort",
        na_position="first",
    ).reset_index(drop=True)

    valid_key_mask = work["ticker"].notna() & (work["ticker"] != "") & work["date"].notna()
    dup_mask = pd.Series(False, index=work.index)
    if valid_key_mask.any():
        dup_mask.loc[valid_key_mask] = work.loc[valid_key_mask, ["ticker", "date"]].duplicated(
            keep="last",
        )
    duplicate_count = int(dup_mask.sum())

    # Evaluate row-level data quality checks on non-duplicate records (and tag duplicates too).
    reasons: list[list[str]] = [[] for _ in range(len(work))]

    missing_date = work["date"].isna()
    missing_ticker = work["ticker"].isna() | (work["ticker"] == "")
    missing_price_mask = work[list(float_cols)].isna()
    missing_vol = work["volume_num"].isna()

    missing_required_count = int(
        (missing_date | missing_ticker | missing_price_mask.any(axis=1) | missing_vol).sum()
    )

    non_finite_mask = pd.Series(False, index=work.index)
    for col in (*float_cols, "volume_num"):
        arr = work[col].to_numpy(dtype="float64", na_value=np.nan)
        non_finite_mask |= np.isinf(arr)

    non_pos_price_mask = pd.Series(False, index=work.index)
    for col in ("open", "high", "low", "close"):
        non_pos_price_mask |= work[col].notna() & (work[col] <= 0.0)

    neg_vol_mask = work["volume_num"].notna() & (work["volume_num"] < 0.0)
    fractional_vol_mask = work["volume_num"].notna() & (
        np.floor(work["volume_num"]) != work["volume_num"]
    )
    invalid_numeric_count = int(
        (non_finite_mask | non_pos_price_mask | neg_vol_mask | fractional_vol_mask).sum()
    )

    invalid_adj_close_mask = (
        work["adj_close"].isna()
        | np.isinf(work["adj_close"].to_numpy(dtype="float64", na_value=np.nan))
        | (work["adj_close"] <= 0.0)
    )
    missing_or_invalid_adj_close = int(invalid_adj_close_mask.sum())

    # OHLC consistency checks (only evaluated where OHLC values are present and finite).
    ohlc_present = work[["open", "high", "low", "close"]].notna().all(axis=1)
    bad_high_low = ohlc_present & (work["high"] < work["low"])
    bad_high_open = ohlc_present & (work["high"] < work["open"])
    bad_high_close = ohlc_present & (work["high"] < work["close"])
    bad_low_open = ohlc_present & (work["low"] > work["open"])
    bad_low_close = ohlc_present & (work["low"] > work["close"])
    ohlc_bad_mask = bad_high_low | bad_high_open | bad_high_close | bad_low_open | bad_low_close
    invalid_ohlc_count = int(ohlc_bad_mask.sum())

    for idx in work.index:
        row_reasons = reasons[idx]
        if dup_mask.iloc[idx]:
            row_reasons.append("duplicate_ticker_date")
        if missing_date.iloc[idx]:
            row_reasons.append("missing_date")
        if missing_ticker.iloc[idx]:
            row_reasons.append("missing_ticker")
        for col in float_cols:
            if missing_price_mask[col].iloc[idx]:
                row_reasons.append(f"missing_{col}")
        if missing_vol.iloc[idx]:
            row_reasons.append("missing_volume")
        if non_finite_mask.iloc[idx]:
            row_reasons.append("non_finite_numeric")
        if non_pos_price_mask.iloc[idx]:
            row_reasons.append("non_positive_price")
        if work["adj_close"].notna().iloc[idx] and work["adj_close"].iloc[idx] <= 0.0:
            row_reasons.append("non_positive_adj_close")
        if neg_vol_mask.iloc[idx]:
            row_reasons.append("negative_volume")
        if fractional_vol_mask.iloc[idx]:
            row_reasons.append("non_integer_volume")
        if bad_high_low.iloc[idx]:
            row_reasons.append("ohlc_high_lt_low")
        if bad_high_open.iloc[idx]:
            row_reasons.append("ohlc_high_lt_open")
        if bad_high_close.iloc[idx]:
            row_reasons.append("ohlc_high_lt_close")
        if bad_low_open.iloc[idx]:
            row_reasons.append("ohlc_low_gt_open")
        if bad_low_close.iloc[idx]:
            row_reasons.append("ohlc_low_gt_close")

    work["validation_reason"] = [";".join(r) for r in reasons]
    accepted_mask = work["validation_reason"] == ""

    accepted = work.loc[accepted_mask].copy()
    accepted["volume"] = accepted["volume_num"].astype("int64")
    accepted["ticker"] = accepted["ticker"].astype("string")
    accepted = accepted[list(CURATED_PRICE_COLUMNS)].reset_index(drop=True)

    rejected = work.loc[~accepted_mask].copy()
    rejected["volume"] = rejected["volume_num"]
    rejected = rejected[list(QUARANTINE_PRICE_COLUMNS)].reset_index(drop=True)

    unobserved_weekdays = count_unobserved_weekdays(accepted["date"]) if not accepted.empty else 0

    return PriceValidationResult(
        accepted=accepted,
        rejected=rejected,
        raw_row_count=raw_row_count,
        duplicate_count=duplicate_count,
        missing_required_fields=missing_required_count,
        invalid_numeric_values=invalid_numeric_count,
        invalid_ohlc_relationships=invalid_ohlc_count,
        missing_or_invalid_adj_close=missing_or_invalid_adj_close,
        unobserved_weekdays_count=unobserved_weekdays,
    )


def date_bounds_from_series(series: pd.Series) -> tuple[date | None, date | None]:
    """Return ``(earliest_date, latest_date)`` from a date Series, or ``(None, None)``."""
    if series.empty:
        return None, None
    clean = normalize_date_series(series).dropna()
    if clean.empty:
        return None, None
    return min(clean), max(clean)
