"""Milestone 4 causal anomaly detection service."""

from __future__ import annotations

from datetime import date

import pandas as pd
from apps.api.cache import TTLCache
from apps.api.config import APISettings
from apps.api.dependencies import (
    ReadOnlyDuckDBProvider,
    cache_get_or_compute,
    make_cached_key,
)
from apps.api.exceptions import InvalidRequestError
from apps.api.schemas.anomalies import (
    AnomaliesResponse,
    AnomalyEventItem,
    AnomalySummaryResponse,
    AnomalyTickerSummaryItem,
)
from apps.api.schemas.common import clean_date_str, clean_float
from apps.api.services._helpers import ensure_ticker_exists, validate_date_range

from market_intelligence.models.anomaly.detector import detect_market_anomalies
from market_intelligence.storage.duckdb_store import DuckDBMarketStore

VALID_ANOMALY_TYPES = {
    "return_outlier",
    "volume_spike",
    "volatility_spike",
    "price_range_outlier",
}


class AnomalyService:
    """Service serving causal statistical anomalies from Milestone 4 outputs or DuckDB."""

    def __init__(
        self,
        settings: APISettings,
        db_provider: ReadOnlyDuckDBProvider,
        cache: TTLCache,
    ) -> None:
        self.settings = settings
        self.db_provider = db_provider
        self.cache = cache

    def _load_all_anomalies(self) -> pd.DataFrame:
        key = make_cached_key("anomalies:all_df")
        return cache_get_or_compute(self.cache, key, self._compute_or_read_anomalies)

    def _compute_or_read_anomalies(self) -> pd.DataFrame:
        csv_path = self.settings.model_eval_dir / "anomaly_events.csv"
        if csv_path.exists():
            df = pd.read_csv(csv_path)
            if not df.empty:
                df["date"] = pd.to_datetime(df["date"]).dt.date.astype(str)
            return df

        def _query(store: DuckDBMarketStore) -> pd.DataFrame:
            prices = store.get_market_prices()
            if prices.empty:
                return pd.DataFrame(
                    columns=[
                        "ticker",
                        "date",
                        "anomaly_type",
                        "observed_metric",
                        "historical_comparison",
                        "severity_score",
                        "explanation",
                    ]
                )
            anoms = detect_market_anomalies(prices)
            if not anoms.empty:
                anoms["date"] = pd.to_datetime(anoms["date"]).dt.date.astype(str)
            return anoms

        return self.db_provider.run(_query)

    def get_anomalies(
        self,
        *,
        ticker: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        anomaly_type: str | None = None,
        min_severity: float | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> AnomaliesResponse:
        """Filter and paginate causal market anomaly events."""
        if limit < 1 or limit > 1000:
            raise InvalidRequestError("Query parameter 'limit' must be between 1 and 1000.")
        if offset < 0:
            raise InvalidRequestError("Query parameter 'offset' must be >= 0.")
        if min_severity is not None and min_severity < 0.0:
            raise InvalidRequestError("Query parameter 'min_severity' must be >= 0.")

        start_iso, end_iso = validate_date_range(start_date, end_date)
        norm_ticker: str | None = None
        if ticker is not None:
            norm_ticker = self.db_provider.run(lambda s: ensure_ticker_exists(s, ticker))

        if anomaly_type is not None and anomaly_type not in VALID_ANOMALY_TYPES:
            raise InvalidRequestError(
                f"Invalid anomaly_type '{anomaly_type}'. Allowed values: "
                f"{', '.join(sorted(VALID_ANOMALY_TYPES))}."
            )

        df = self._load_all_anomalies().copy()
        if not df.empty:
            if norm_ticker is not None:
                df = df[df["ticker"] == norm_ticker]
            if start_iso is not None:
                df = df[df["date"] >= start_iso]
            if end_iso is not None:
                df = df[df["date"] <= end_iso]
            if anomaly_type is not None:
                df = df[df["anomaly_type"] == anomaly_type]
            if min_severity is not None:
                df = df[df["severity_score"] >= min_severity]

            df = df.sort_values(
                ["date", "severity_score"], ascending=[False, False], kind="mergesort"
            ).reset_index(drop=True)

        total = int(len(df))
        sliced = df.iloc[offset : offset + limit] if total > 0 else df
        events = [
            AnomalyEventItem(
                ticker=str(r["ticker"]),
                date=clean_date_str(r["date"]) or "",
                anomaly_type=str(r["anomaly_type"]),
                observed_metric=clean_float(r["observed_metric"]) or 0.0,
                historical_comparison=clean_float(r["historical_comparison"]) or 0.0,
                severity_score=clean_float(r["severity_score"]) or 0.0,
                explanation=str(r["explanation"]),
            )
            for _, r in sliced.iterrows()
        ]
        return AnomaliesResponse(total_count=total, limit=limit, offset=offset, events=events)

    def get_summary(self) -> AnomalySummaryResponse:
        """Return aggregate anomaly counts per ticker and category (cached)."""
        key = make_cached_key("anomalies:summary")
        return cache_get_or_compute(self.cache, key, self._compute_summary)

    def _compute_summary(self) -> AnomalySummaryResponse:
        df = self._load_all_anomalies()
        if df.empty:
            return AnomalySummaryResponse(total_anomalies=0, tickers=[])

        items: list[AnomalyTickerSummaryItem] = []
        for ticker, grp in df.groupby("ticker", sort=True):
            counts = {str(k): int(v) for k, v in grp["anomaly_type"].value_counts().items()}
            items.append(
                AnomalyTickerSummaryItem(
                    ticker=str(ticker),
                    total_anomalies=int(len(grp)),
                    counts_by_type=counts,
                )
            )
        return AnomalySummaryResponse(total_anomalies=int(len(df)), tickers=items)
