"""Milestone 4 forecasting evaluation & artifact availability service."""

from __future__ import annotations

import pandas as pd
from apps.api.cache import TTLCache
from apps.api.config import APISettings
from apps.api.dependencies import (
    ReadOnlyDuckDBProvider,
    cache_get_or_compute,
    make_cached_key,
)
from apps.api.exceptions import ResourceNotFoundError
from apps.api.schemas.common import clean_date_str, clean_float
from apps.api.schemas.forecasting import (
    BaselineComparisonItem,
    ForecastComparisonResponse,
    ForecastEvaluationResponse,
    LatestForecastResponse,
)
from apps.api.services._helpers import (
    ensure_ticker_exists,
    map_forecast_metric_row,
    validate_ticker,
)

from market_intelligence.storage.duckdb_store import DuckDBMarketStore


class ForecastingService:
    """Serves held-out forecasting metrics, baseline comparisons, and honest live availability."""

    def __init__(
        self,
        settings: APISettings,
        db_provider: ReadOnlyDuckDBProvider,
        cache: TTLCache,
    ) -> None:
        self.settings = settings
        self.db_provider = db_provider
        self.cache = cache

    def _load_eval_table(self, filename: str) -> pd.DataFrame:
        path = self.settings.model_eval_dir / filename
        if not path.exists():
            raise ResourceNotFoundError(
                f"Evaluation artifact '{filename}' is not available.",
            )
        return pd.read_csv(path)

    def _ensure_known_ticker(self, ticker: str) -> str:
        norm = validate_ticker(ticker)
        try:
            return self.db_provider.run(lambda s: ensure_ticker_exists(s, norm))
        except Exception as exc:
            # Allow evaluation-only lookup if ticker appears in forecast_metrics.csv
            eval_path = self.settings.model_eval_dir / "forecast_metrics.csv"
            if eval_path.exists():
                df = pd.read_csv(eval_path)
                if norm in set(df["ticker"].astype(str).str.upper()):
                    return norm
            raise exc

    def _find_serialized_model_files(self, ticker: str) -> list[str]:
        if not self.settings.models_dir.exists():
            return []
        patterns = [f"{ticker}*.joblib", f"{ticker.lower()}*.joblib", f"{ticker}*.pkl", "*.joblib"]
        found: list[str] = []
        for pattern in patterns:
            for p in sorted(self.settings.models_dir.glob(pattern)):
                if p.name not in found and (
                    p.name.upper().startswith(ticker) or pattern == "*.joblib"
                ):
                    found.append(p.name)
        return found

    def get_latest_forecast(self, ticker: str) -> LatestForecastResponse:
        """Return latest forecast if serialized artifact exists; otherwise report unavailable."""
        norm = self._ensure_known_ticker(ticker)

        eval_items = []
        eval_path = self.settings.model_eval_dir / "forecast_metrics.csv"
        if eval_path.exists():
            df = pd.read_csv(eval_path)
            sub = df[df["ticker"] == norm]
            eval_items = [map_forecast_metric_row(r) for _, r in sub.iterrows()]

        model_files = self._find_serialized_model_files(norm)
        latest_feature_date: str | None = None
        try:

            def _latest_feat(store: DuckDBMarketStore) -> str | None:
                feat_df = store.get_market_features([norm])
                if feat_df.empty:
                    return None
                return clean_date_str(feat_df["date"].max())

            latest_feature_date = self.db_provider.run(_latest_feat)
        except Exception:
            latest_feature_date = None

        if not model_files:
            return LatestForecastResponse(
                ticker=norm,
                available=False,
                status="unavailable",
                prediction_date=None,
                predicted_5d_return=None,
                model_name=None,
                model_metadata={
                    "latest_feature_date": latest_feature_date,
                    "serialized_artifacts_found": 0,
                    "retraining_on_get": False,
                },
                evaluation_metrics=eval_items,
                reason=(
                    f"No serialized live inference model artifact exists for '{norm}'. "
                    "Milestone 4 generated held-out evaluation reports only; GET endpoints "
                    "never fabricate predictions or retrain models during request handling."
                ),
            )

        # Even if a generic file exists, do not guess feature compatibility without explicit schema.
        return LatestForecastResponse(
            ticker=norm,
            available=False,
            status="unavailable",
            prediction_date=None,
            predicted_5d_return=None,
            model_name=None,
            model_metadata={
                "latest_feature_date": latest_feature_date,
                "discovered_files": model_files,
                "retraining_on_get": False,
            },
            evaluation_metrics=eval_items,
            reason=(
                "Discovered model artifact(s) without verified Milestone 4 live inference "
                "pipeline metadata. Refusing to fabricate unverified predictions."
            ),
        )

    def get_evaluation(self, ticker: str) -> ForecastEvaluationResponse:
        """Return held-out evaluation metrics and baseline comparisons for one ticker."""
        norm = self._ensure_known_ticker(ticker)
        key = make_cached_key("forecast:eval", norm)
        return cache_get_or_compute(self.cache, key, self._compute_evaluation, norm)

    def _compute_evaluation(self, norm: str) -> ForecastEvaluationResponse:
        metrics_df = self._load_eval_table("forecast_metrics.csv")
        sub = metrics_df[metrics_df["ticker"] == norm]
        if sub.empty:
            raise ResourceNotFoundError(
                f"No forecasting evaluation metrics found for ticker '{norm}'.",
            )

        models = [map_forecast_metric_row(r) for _, r in sub.iterrows()]
        first = models[0]

        baselines: list[BaselineComparisonItem] = []
        base_path = self.settings.model_eval_dir / "baseline_comparison.csv"
        if base_path.exists():
            base_df = pd.read_csv(base_path)
            b_sub = base_df[base_df["ticker"] == norm]
            for _, row in b_sub.iterrows():
                baselines.append(
                    BaselineComparisonItem(
                        model=str(row["model"]),
                        rmse=clean_float(row["rmse"]) or 0.0,
                        mae=clean_float(row["mae"]) or 0.0,
                        r2_oos=clean_float(row["r2_oos"]) or 0.0,
                        directional_accuracy=clean_float(row["directional_accuracy"]) or 0.0,
                        rmse_vs_zero_diff=clean_float(row["rmse_vs_zero_diff"]) or 0.0,
                        rmse_vs_hist_mean_diff=clean_float(row["rmse_vs_hist_mean_diff"]) or 0.0,
                        beats_zero_rmse=bool(row["beats_zero_rmse"]),
                        beats_hist_mean_rmse=bool(row["beats_hist_mean_rmse"]),
                    )
                )

        return ForecastEvaluationResponse(
            ticker=norm,
            test_sample_size=first.test_obs,
            evaluation_start_date=first.test_start_date,
            evaluation_end_date=first.test_end_date,
            purge_gap_sessions=first.purge_gap_sessions,
            models=models,
            baseline_comparisons=baselines,
        )

    def get_comparison(self, *, tickers: list[str] | None = None) -> ForecastComparisonResponse:
        """Return multi-ticker held-out evaluation comparison across all models."""
        norm_list = [validate_ticker(t) for t in tickers] if tickers else None
        key = make_cached_key("forecast:comp", ",".join(norm_list) if norm_list else "ALL")
        return cache_get_or_compute(self.cache, key, self._compute_comparison, norm_list)

    def _compute_comparison(self, tickers: list[str] | None) -> ForecastComparisonResponse:
        metrics_df = self._load_eval_table("forecast_metrics.csv")
        if tickers:
            available = set(metrics_df["ticker"].astype(str).unique())
            missing = [t for t in tickers if t not in available]
            if missing:
                raise ResourceNotFoundError(
                    f"No evaluation metrics found for ticker(s): {', '.join(missing)}",
                )
            sub = metrics_df[metrics_df["ticker"].isin(tickers)]
        else:
            sub = metrics_df

        results = [map_forecast_metric_row(r) for _, r in sub.iterrows()]
        selected_tickers = list(dict.fromkeys(item.ticker for item in results))
        return ForecastComparisonResponse(tickers=selected_tickers, results=results)
