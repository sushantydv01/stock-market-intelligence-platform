"""Ingestion and Parquet storage for official FRED DGS3MO US Treasury risk-free yields."""

from __future__ import annotations

import io
import os
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import requests

from market_intelligence.analytics.risk_free import (
    TRADING_DAYS_PER_YEAR,
    annualized_to_daily_rate,
)
from market_intelligence.ingestion.yfinance_client import YFinanceClient
from market_intelligence.storage.parquet_store import upsert_dataframe
from market_intelligence.validation.market_data_validation import normalize_date_series

FRED_DGS3MO_SERIES_ID = "DGS3MO"
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
YFINANCE_FALLBACK_TICKER = "^IRX"

RISK_FREE_COLUMNS: tuple[str, ...] = (
    "date",
    "observation_date",
    "series_id",
    "yield_pct",
    "annualized_rate",
    "daily_rf_rate",
    "units",
    "yield_convention",
    "source",
    "retrieved_at",
)


def parse_fred_yield_csv(
    csv_text: str,
    *,
    series_id: str = FRED_DGS3MO_SERIES_ID,
    retrieved_at: str | None = None,
    trading_days: int = TRADING_DAYS_PER_YEAR,
) -> pd.DataFrame:
    """Parse FRED CSV text (handling blank/'.' holiday gaps without fabricating zeros)."""
    raw = pd.read_csv(io.StringIO(csv_text))
    if raw.empty:
        raise ValueError(f"FRED CSV for '{series_id}' is empty.")

    date_col = "observation_date" if "observation_date" in raw.columns else raw.columns[0]
    val_col = series_id if series_id in raw.columns else raw.columns[1]

    obs_dates = normalize_date_series(raw[date_col])
    # FRED encodes bank holidays/unobserved dates as '' or '.' -> coerce to NaN and drop.
    yield_pct = pd.to_numeric(raw[val_col].replace(".", pd.NA), errors="coerce").astype("float64")
    annualized_rate = yield_pct / 100.0
    daily_rf_rate = annualized_to_daily_rate(annualized_rate, trading_days=trading_days)
    ts = retrieved_at or datetime.now(tz=UTC).isoformat()

    parsed = (
        pd.DataFrame(
            {
                "date": obs_dates,
                "observation_date": obs_dates,
                "series_id": series_id,
                "yield_pct": yield_pct,
                "annualized_rate": annualized_rate,
                "daily_rf_rate": daily_rf_rate,
                "units": "percent_per_annum",
                "yield_convention": (
                    "constant_maturity_3m_bey_compounded_252d: (1 + yield_pct/100)^(1/252) - 1"
                ),
                "source": "FRED",
                "retrieved_at": ts,
            }
        )
        .dropna(subset=["date", "yield_pct", "annualized_rate", "daily_rf_rate"])
        .sort_values("date", kind="mergesort")
        .reset_index(drop=True)
    )
    return parsed[list(RISK_FREE_COLUMNS)]


def fetch_fred_series_csv(
    series_id: str = FRED_DGS3MO_SERIES_ID,
    *,
    timeout_seconds: float = 20.0,
) -> str:
    """Download public FRED CSV series without requiring an API key."""
    url = FRED_CSV_URL.format(series_id=series_id)
    response = requests.get(url, timeout=timeout_seconds)
    response.raise_for_status()
    return response.text


def fetch_and_store_risk_free_rates(
    *,
    data_dir: Path = Path("data"),
    series_id: str = FRED_DGS3MO_SERIES_ID,
    start_date: date | str | None = None,
    end_date: date | str | None = None,
    allow_yfinance_fallback: bool = True,
    fred_fetch_fn=fetch_fred_series_csv,
    yf_client: YFinanceClient | None = None,
) -> pd.DataFrame:
    """Fetch official FRED ``DGS3MO`` yields and persist to Parquet.

    Falls back to Yahoo Finance ``^IRX`` only when FRED is unreachable AND
    ``allow_yfinance_fallback=True``, explicitly tagging fallback rows with
    ``source='yfinance_fallback'``. Never silently substitutes zero.
    """
    retrieved_at = datetime.now(tz=UTC).isoformat()
    incoming: pd.DataFrame

    try:
        csv_text = fred_fetch_fn(series_id)
        incoming = parse_fred_yield_csv(
            csv_text,
            series_id=series_id,
            retrieved_at=retrieved_at,
        )
    except Exception as fred_exc:  # noqa: BLE001
        if not allow_yfinance_fallback:
            raise RuntimeError(
                f"Failed to retrieve official FRED '{series_id}': {fred_exc}"
            ) from fred_exc

        client = yf_client or YFinanceClient()
        prices_df, _ = client.fetch_ticker_history(
            YFINANCE_FALLBACK_TICKER,
            start_date=start_date,
            end_date=end_date,
            period="10y",
        )
        if prices_df.empty:
            raise RuntimeError(
                f"FRED '{series_id}' failed ({fred_exc}) and yfinance fallback returned no data."
            ) from fred_exc

        yield_pct = pd.to_numeric(prices_df["close"], errors="coerce").astype("float64")
        annualized_rate = yield_pct / 100.0
        daily_rf_rate = annualized_to_daily_rate(annualized_rate)
        obs_dates = normalize_date_series(prices_df["date"])
        incoming = (
            pd.DataFrame(
                {
                    "date": obs_dates,
                    "observation_date": obs_dates,
                    "series_id": YFINANCE_FALLBACK_TICKER,
                    "yield_pct": yield_pct,
                    "annualized_rate": annualized_rate,
                    "daily_rf_rate": daily_rf_rate,
                    "units": "percent_per_annum",
                    "yield_convention": (
                        "13w_tbill_index_fallback_compounded_252d: (1 + yield_pct/100)^(1/252) - 1"
                    ),
                    "source": "yfinance_fallback",
                    "retrieved_at": retrieved_at,
                }
            )
            .dropna(subset=["date", "yield_pct", "annualized_rate", "daily_rf_rate"])
            .reset_index(drop=True)
        )

    if start_date is not None:
        s_date = pd.Timestamp(start_date).date()
        incoming = incoming[incoming["date"] >= s_date]
    if end_date is not None:
        e_date = pd.Timestamp(end_date).date()
        incoming = incoming[incoming["date"] <= e_date]
    incoming = incoming.reset_index(drop=True)

    if incoming.empty:
        raise ValueError("No valid risk-free yield observations available after date filtering.")

    out_path = Path(data_dir) / "reference" / "risk_free_rates.parquet"
    existing = load_risk_free_rates(data_dir=data_dir)
    # Only merge against records from the same series_id so replacing fallback with FRED is clean.
    if not existing.empty:
        active_sid = str(incoming["series_id"].iloc[0])
        existing = existing[existing["series_id"] == active_sid].copy()

    merged = upsert_dataframe(
        existing,
        incoming,
        key_cols=["series_id", "date"],
        sort_cols=["date"],
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".parquet.tmp")
    merged[list(RISK_FREE_COLUMNS)].to_parquet(
        tmp_path,
        engine="pyarrow",
        compression="snappy",
        index=False,
    )
    os.replace(tmp_path, out_path)
    return merged


def load_risk_free_rates(
    data_dir: Path = Path("data"),
    *,
    series_id: str | None = None,
) -> pd.DataFrame:
    """Load persisted reference risk-free rates or return an empty typed DataFrame."""
    path = Path(data_dir) / "reference" / "risk_free_rates.parquet"
    if not path.exists():
        return pd.DataFrame(columns=list(RISK_FREE_COLUMNS))
    df = pd.read_parquet(path)
    if not df.empty:
        df["date"] = normalize_date_series(df["date"])
        if "observation_date" in df.columns:
            df["observation_date"] = normalize_date_series(df["observation_date"])
        else:
            df["observation_date"] = df["date"]
        if series_id is not None and "series_id" in df.columns:
            df = df[df["series_id"] == series_id].reset_index(drop=True)
    return df
