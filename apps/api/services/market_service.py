"""Market data, health, and readiness service."""

from __future__ import annotations

from datetime import date

import duckdb
from apps.api.cache import TTLCache
from apps.api.config import APISettings
from apps.api.dependencies import (
    ReadOnlyDuckDBProvider,
    cache_get_or_compute,
    make_cached_key,
)
from apps.api.exceptions import InvalidRequestError
from apps.api.schemas.common import (
    ComponentReadiness,
    HealthResponse,
    ReadinessResponse,
    clean_date_str,
    clean_float,
    clean_int,
)
from apps.api.schemas.market import (
    CorporateActionItem,
    CorporateActionsResponse,
    MarketHistoryResponse,
    MarketOverviewItem,
    MarketOverviewResponse,
    OHLCVBar,
    TickerAvailabilityItem,
    TickerListResponse,
)
from apps.api.services._helpers import (
    ensure_ticker_exists,
    load_curated_prices_or_404,
    utc_now_iso,
    validate_date_range,
)

from market_intelligence.storage.duckdb_store import DuckDBMarketStore


class MarketService:
    """Service serving health checks, ticker availability, overview, OHLCV, and actions."""

    def __init__(
        self,
        settings: APISettings,
        db_provider: ReadOnlyDuckDBProvider,
        cache: TTLCache,
    ) -> None:
        self.settings = settings
        self.db_provider = db_provider
        self.cache = cache

    def get_health(self) -> HealthResponse:
        """Return lightweight API process liveness status."""
        return HealthResponse(
            app_name=self.settings.app_name,
            version=self.settings.app_version,
            environment=self.settings.api_env,
            timestamp=utc_now_iso(),
        )

    def get_readiness(self) -> ReadinessResponse:
        """Inspect DuckDB, market data, risk-free rates, features, and model artifacts."""
        db_ok, db_detail = self.db_provider.is_available()
        market_count = 0
        rf_count = 0
        features_count = 0

        if db_ok:

            def _inspect_db(store: DuckDBMarketStore) -> tuple[int, int, int]:
                avail_df = store.get_data_availability()
                m_cnt = int(avail_df["row_count"].sum()) if not avail_df.empty else 0
                try:
                    rf_cnt = int(len(store.get_risk_free_rates()))
                except duckdb.Error:
                    rf_cnt = 0
                try:
                    feat_cnt = int(
                        store.connect()
                        .execute("SELECT COUNT(*) FROM market_features")
                        .fetchone()[0]
                    )
                except duckdb.Error:
                    feat_cnt = 0
                return m_cnt, rf_cnt, feat_cnt

            market_count, rf_count, features_count = self.db_provider.run(_inspect_db)

        market_ok = db_ok and market_count > 0
        features_parquet = self.settings.data_dir / "features" / "market_features.parquet"
        features_ok = (db_ok and features_count > 0) or features_parquet.exists()

        eval_csv = self.settings.model_eval_dir / "forecast_metrics.csv"
        eval_ok = eval_csv.exists()

        model_files = (
            list(self.settings.models_dir.glob("*.joblib"))
            + list(self.settings.models_dir.glob("*.pkl"))
            if self.settings.models_dir.exists()
            else []
        )
        serialized_ok = len(model_files) > 0

        if not db_ok:
            status = "not_ready"
        elif market_ok and rf_count > 0 and eval_ok:
            status = "ready"
        else:
            status = "degraded"

        components = {
            "duckdb": ComponentReadiness(
                available=db_ok,
                required=True,
                detail=db_detail,
            ),
            "curated_market_prices": ComponentReadiness(
                available=market_ok,
                required=True,
                detail="Curated OHLCV and Adjusted Close views readable."
                if market_ok
                else "No curated market price records available.",
                record_count=market_count,
            ),
            "risk_free_rates": ComponentReadiness(
                available=rf_count > 0,
                required=True,
                detail="FRED DGS3MO reference risk-free rates available."
                if rf_count > 0
                else "Reference risk-free rates missing.",
                record_count=rf_count,
            ),
            "engineered_features": ComponentReadiness(
                available=features_ok,
                required=False,
                detail="Engineered Milestone 4 feature dataset available."
                if features_ok
                else "Engineered feature dataset unavailable.",
                record_count=features_count if features_count > 0 else None,
            ),
            "forecast_evaluation_reports": ComponentReadiness(
                available=eval_ok,
                required=False,
                detail="Held-out forecasting evaluation tables available."
                if eval_ok
                else "Milestone 4 forecast evaluation CSVs missing.",
            ),
            "serialized_forecast_models": ComponentReadiness(
                available=serialized_ok,
                required=False,
                detail=(
                    f"{len(model_files)} serialized model artifact(s) available."
                    if serialized_ok
                    else "No serialized live forecast model artifacts found (expected in M4)."
                ),
                record_count=len(model_files),
            ),
        }

        return ReadinessResponse(
            status=status,
            api_running=True,
            database_accessible=db_ok,
            market_data_available=market_ok,
            analytical_storage_available=db_ok and market_ok,
            features_available=features_ok,
            forecasting_artifacts_available=eval_ok,
            serialized_model_artifacts_available=serialized_ok,
            timestamp=utc_now_iso(),
            components=components,
        )

    def list_tickers(self) -> TickerListResponse:
        """List curated tickers and date coverage (cached)."""
        key = make_cached_key("market:tickers")
        return cache_get_or_compute(self.cache, key, self._compute_tickers)

    def _compute_tickers(self) -> TickerListResponse:
        def _query(store: DuckDBMarketStore) -> list[TickerAvailabilityItem]:
            df = store.get_data_availability()
            return [
                TickerAvailabilityItem(
                    ticker=str(row["ticker"]),
                    row_count=clean_int(row["row_count"]) or 0,
                    earliest_date=clean_date_str(row["earliest_date"]) or "",
                    latest_date=clean_date_str(row["latest_date"]) or "",
                )
                for _, row in df.iterrows()
            ]

        items = self.db_provider.run(_query)
        return TickerListResponse(count=len(items), tickers=items)

    def get_overview(self) -> MarketOverviewResponse:
        """Return latest adjusted & unadjusted close snapshot per instrument (cached)."""
        key = make_cached_key("market:overview")
        return cache_get_or_compute(self.cache, key, self._compute_overview)

    def _compute_overview(self) -> MarketOverviewResponse:
        def _query(store: DuckDBMarketStore) -> MarketOverviewResponse:
            avail = store.get_data_availability()
            prices = store.get_market_prices()
            items: list[MarketOverviewItem] = []

            for _, a_row in avail.iterrows():
                ticker = str(a_row["ticker"])
                sub = prices[prices["ticker"] == ticker].sort_values("date", kind="mergesort")
                if sub.empty:
                    continue
                latest = sub.iloc[-1]
                prev = sub.iloc[-2] if len(sub) >= 2 else None

                latest_adj = float(latest["adj_close"])
                latest_raw = float(latest["close"])

                if (
                    prev is not None
                    and float(prev["adj_close"]) > 0.0
                    and float(prev["close"]) > 0.0
                ):
                    prev_adj = float(prev["adj_close"])
                    prev_raw = float(prev["close"])
                    adj_chg = clean_float(latest_adj - prev_adj)
                    adj_pct = clean_float(latest_adj / prev_adj - 1.0)
                    raw_chg = clean_float(latest_raw - prev_raw)
                    raw_pct = clean_float(latest_raw / prev_raw - 1.0)
                else:
                    adj_chg = adj_pct = raw_chg = raw_pct = None

                items.append(
                    MarketOverviewItem(
                        ticker=ticker,
                        latest_date=clean_date_str(latest["date"]) or "",
                        latest_adj_close=latest_adj,
                        latest_raw_close=latest_raw,
                        daily_adj_close_change=adj_chg,
                        daily_adj_close_pct_change=adj_pct,
                        daily_raw_close_change=raw_chg,
                        daily_raw_close_pct_change=raw_pct,
                        volume=clean_int(latest["volume"]) or 0,
                        coverage_start_date=clean_date_str(a_row["earliest_date"]) or "",
                        coverage_end_date=clean_date_str(a_row["latest_date"]) or "",
                        trading_days=clean_int(a_row["row_count"]) or len(sub),
                    )
                )

            as_of = max((i.latest_date for i in items), default=None)
            return MarketOverviewResponse(as_of_date=as_of, count=len(items), instruments=items)

        return self.db_provider.run(_query)

    def get_history(
        self,
        ticker: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> MarketHistoryResponse:
        """Return paginated OHLCV + Adjusted Close price history."""
        if limit < 1 or limit > 5000:
            raise InvalidRequestError("Query parameter 'limit' must be between 1 and 5000.")
        if offset < 0:
            raise InvalidRequestError("Query parameter 'offset' must be >= 0.")

        def _query(store: DuckDBMarketStore) -> MarketHistoryResponse:
            norm, df = load_curated_prices_or_404(
                store, ticker, start_date=start_date, end_date=end_date
            )
            df = df.sort_values("date", kind="mergesort").reset_index(drop=True)
            total = int(len(df))
            sliced = df.iloc[offset : offset + limit]
            bars = [
                OHLCVBar(
                    date=clean_date_str(r["date"]) or "",
                    open=float(r["open"]),
                    high=float(r["high"]),
                    low=float(r["low"]),
                    close=float(r["close"]),
                    adj_close=float(r["adj_close"]),
                    volume=clean_int(r["volume"]) or 0,
                )
                for _, r in sliced.iterrows()
            ]
            return MarketHistoryResponse(
                ticker=norm,
                interval="1d",
                total_rows=total,
                limit=limit,
                offset=offset,
                start_date=clean_date_str(df["date"].iloc[0]) if total > 0 else None,
                end_date=clean_date_str(df["date"].iloc[-1]) if total > 0 else None,
                records=bars,
            )

        return self.db_provider.run(_query)

    def get_corporate_actions(
        self,
        ticker: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> CorporateActionsResponse:
        """Return chronological dividends and stock splits for a validated ticker."""
        start_iso, end_iso = validate_date_range(start_date, end_date)

        def _query(store: DuckDBMarketStore) -> CorporateActionsResponse:
            norm = ensure_ticker_exists(store, ticker)
            df = store.get_corporate_actions([norm], start_date=start_iso, end_date=end_iso)
            df = df.sort_values("effective_date", kind="mergesort").reset_index(drop=True)
            events = [
                CorporateActionItem(
                    ticker=str(r["ticker"]),
                    effective_date=clean_date_str(r["effective_date"]) or "",
                    dividend_amount=clean_float(r.get("dividend_amount")),
                    stock_split_ratio=clean_float(r.get("stock_split_ratio")),
                    source=str(r.get("source", "")),
                )
                for _, r in df.iterrows()
            ]
            return CorporateActionsResponse(ticker=norm, count=len(events), events=events)

        return self.db_provider.run(_query)
