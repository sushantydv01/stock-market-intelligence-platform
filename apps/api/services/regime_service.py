"""Milestone 4 descriptive volatility regime service."""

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
from apps.api.schemas.common import clean_date_str, clean_float, clean_int
from apps.api.schemas.regimes import (
    RegimeHistoryPoint,
    RegimeHistoryResponse,
    RegimeStatsItem,
    RegimeSummaryResponse,
)
from apps.api.services._helpers import ensure_ticker_exists, validate_date_range, validate_ticker

from market_intelligence.models.regimes.detector import (
    REGIME_LABELS,
    RegimeResult,
    classify_volatility_regimes,
)
from market_intelligence.storage.duckdb_store import DuckDBMarketStore


class RegimeService:
    """Service serving descriptive trailing 20-day volatility regimes and transitions."""

    def __init__(
        self,
        settings: APISettings,
        db_provider: ReadOnlyDuckDBProvider,
        cache: TTLCache,
    ) -> None:
        self.settings = settings
        self.db_provider = db_provider
        self.cache = cache

    def _compute_ticker_regimes(self, ticker: str) -> RegimeResult:
        norm = validate_ticker(ticker)
        key = make_cached_key("regimes:result", norm)

        def _compute() -> RegimeResult:
            def _query(store: DuckDBMarketStore) -> RegimeResult:
                t_norm = ensure_ticker_exists(store, norm)
                prices = store.get_market_prices([t_norm])
                try:
                    return classify_volatility_regimes(prices, ticker=t_norm)
                except ValueError as exc:
                    raise InvalidRequestError(str(exc)) from exc

            return self.db_provider.run(_query)

        return cache_get_or_compute(self.cache, key, _compute)

    def get_history(
        self,
        ticker: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> RegimeHistoryResponse:
        """Return chronological descriptive volatility regime history for a ticker."""
        if limit < 1 or limit > 5000:
            raise InvalidRequestError("Query parameter 'limit' must be between 1 and 5000.")
        if offset < 0:
            raise InvalidRequestError("Query parameter 'offset' must be >= 0.")
        start_iso, end_iso = validate_date_range(start_date, end_date)

        res = self._compute_ticker_regimes(ticker)
        df = res.regime_series_df.copy()
        df["date_iso"] = df["date"].map(clean_date_str)

        if start_iso is not None:
            df = df[df["date_iso"] >= start_iso]
        if end_iso is not None:
            df = df[df["date_iso"] <= end_iso]

        df = df.reset_index(drop=True)
        total = int(len(df))
        sliced = df.iloc[offset : offset + limit]

        records = [
            RegimeHistoryPoint(
                date=str(r["date_iso"] or ""),
                split=str(r["split"]),
                vol_20d=clean_float(r["vol_20d"]),
                ret_1d=clean_float(r["ret_1d"]),
                regime=str(r["regime"]) if pd.notna(r["regime"]) else None,
            )
            for _, r in sliced.iterrows()
        ]
        norm = validate_ticker(ticker)
        return RegimeHistoryResponse(
            ticker=norm,
            total_rows=total,
            limit=limit,
            offset=offset,
            low_vol_threshold=float(res.low_threshold),
            high_vol_threshold=float(res.high_threshold),
            records=records,
        )

    def get_summary(self, ticker: str) -> RegimeSummaryResponse:
        """Return regime duration, return/vol stats, and transition matrix for a ticker."""
        norm = self.db_provider.run(lambda s: ensure_ticker_exists(s, ticker))
        key = make_cached_key("regimes:summary", norm)
        return cache_get_or_compute(self.cache, key, self._build_summary, norm)

    def _build_summary(self, norm: str) -> RegimeSummaryResponse:
        sum_path = self.settings.model_eval_dir / "regime_summary.csv"
        trans_path = self.settings.model_eval_dir / "regime_transitions.csv"

        if sum_path.exists() and trans_path.exists():
            sum_df = pd.read_csv(sum_path)
            trans_df = pd.read_csv(trans_path)
            sub_sum = sum_df[sum_df["ticker"] == norm]
            sub_trans = trans_df[trans_df["ticker"] == norm]
            if not sub_sum.empty and not sub_trans.empty:
                return self._format_summary(
                    norm,
                    sub_sum,
                    sub_trans,
                    low_threshold=float(sub_sum["low_vol_threshold"].iloc[0]),
                    high_threshold=float(sub_sum["high_vol_threshold"].iloc[0]),
                )

        res = self._compute_ticker_regimes(norm)
        return self._format_summary(
            norm,
            res.regime_summary_df,
            res.transition_matrix_df,
            low_threshold=res.low_threshold,
            high_threshold=res.high_threshold,
        )

    @staticmethod
    def _format_summary(
        ticker: str,
        summary_df: pd.DataFrame,
        transition_df: pd.DataFrame,
        *,
        low_threshold: float,
        high_threshold: float,
    ) -> RegimeSummaryResponse:
        regimes = [
            RegimeStatsItem(
                regime=str(r["regime"]),
                days=clean_int(r["days"]) or 0,
                pct_of_sample=clean_float(r["pct_of_sample"]) or 0.0,
                mean_daily_return=clean_float(r["mean_daily_return"]),
                annualized_return_approx=clean_float(r["annualized_return_approx"]),
                realized_annualized_vol=clean_float(r["realized_annualized_vol"]),
                avg_spell_days=clean_float(r["avg_spell_days"]) or 0.0,
                max_spell_days=clean_int(r["max_spell_days"]) or 0,
                self_transition_prob=clean_float(r["self_transition_prob"]) or 0.0,
            )
            for _, r in summary_df.iterrows()
        ]
        trans_matrix: dict[str, dict[str, float]] = {}
        for _, r in transition_df.iterrows():
            from_reg = str(r["from_regime"])
            trans_matrix[from_reg] = {lbl: clean_float(r.get(lbl)) or 0.0 for lbl in REGIME_LABELS}
        return RegimeSummaryResponse(
            ticker=ticker,
            low_vol_threshold=float(low_threshold),
            high_vol_threshold=float(high_threshold),
            regimes=regimes,
            transition_matrix=trans_matrix,
        )
