"""Milestone 3 quantitative analytics service."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from apps.api.cache import TTLCache
from apps.api.dependencies import (
    ReadOnlyDuckDBProvider,
    cache_get_or_compute,
    make_cached_key,
)
from apps.api.exceptions import InvalidRequestError, ResourceNotFoundError
from apps.api.schemas.analytics import (
    BenchmarkMetricsResponse,
    CorrelationMatrixResponse,
    DrawdownEpisodeItem,
    DrawdownPoint,
    DrawdownResponse,
    PerformanceMetricsResponse,
    RiskMetricsResponse,
    RollingCorrelationPoint,
)
from apps.api.schemas.common import clean_date_str, clean_float, clean_int
from apps.api.services._helpers import (
    load_curated_prices_or_404,
    validate_date_range,
    validate_ticker,
)

from market_intelligence.analytics.benchmark import compute_benchmark_metrics
from market_intelligence.analytics.correlation import (
    compute_return_correlation_matrices,
    compute_rolling_pairwise_correlations,
)
from market_intelligence.analytics.efficiency import compute_efficiency_metrics
from market_intelligence.analytics.returns import (
    TRADING_DAYS_PER_YEAR,
    compute_rolling_returns,
    compute_simple_returns,
    prepare_price_series,
    summarize_returns,
)
from market_intelligence.analytics.risk import (
    compute_drawdown_series,
    compute_risk_metrics,
    extract_drawdown_episodes,
)
from market_intelligence.analytics.risk_free import align_risk_free_rates
from market_intelligence.storage.duckdb_store import DuckDBMarketStore


class AnalyticsService:
    """Service wrapping Milestone 3 returns, risk, benchmark, correlation, and drawdown engines."""

    def __init__(self, db_provider: ReadOnlyDuckDBProvider, cache: TTLCache) -> None:
        self.db_provider = db_provider
        self.cache = cache

    def _load_price_series(
        self,
        store: DuckDBMarketStore,
        ticker: str,
        start_date: date | None,
        end_date: date | None,
    ) -> tuple[str, pd.Series]:
        norm, df = load_curated_prices_or_404(
            store, ticker, start_date=start_date, end_date=end_date
        )
        if len(df) < 2:
            raise InvalidRequestError(
                f"Insufficient price observations for '{norm}' in the requested date range.",
            )
        prices = prepare_price_series(df, ticker=norm, price_col="adj_close")
        return norm, prices

    def _load_aligned_rf(
        self,
        store: DuckDBMarketStore,
        target_dates: pd.DatetimeIndex,
    ) -> tuple[pd.Series | None, str | None]:
        rf_df = store.get_risk_free_rates()
        if rf_df.empty:
            return None, None
        series_id = str(rf_df["series_id"].iloc[0]) if "series_id" in rf_df.columns else "DGS3MO"
        source = str(rf_df["source"].iloc[0]) if "source" in rf_df.columns else "fred"
        aligned = align_risk_free_rates(pd.Series(target_dates, index=target_dates), rf_df)
        return aligned, f"{source}:{series_id}"

    def get_performance(
        self,
        ticker: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> PerformanceMetricsResponse:
        """Compute Adjusted Close return and consistency summary."""
        start_iso, end_iso = validate_date_range(start_date, end_date)
        norm_req = validate_ticker(ticker)
        key = make_cached_key("analytics:perf", norm_req, start_iso, end_iso)
        return cache_get_or_compute(
            self.cache, key, self._compute_performance, norm_req, start_date, end_date
        )

    def _compute_performance(
        self,
        ticker: str,
        start_date: date | None,
        end_date: date | None,
    ) -> PerformanceMetricsResponse:
        def _query(store: DuckDBMarketStore) -> PerformanceMetricsResponse:
            norm, prices = self._load_price_series(store, ticker, start_date, end_date)
            rets = compute_simple_returns(prices)
            summary = summarize_returns(prices)
            rolling = compute_rolling_returns(prices)
            period_returns = {
                horizon: (
                    clean_float(rolling[f"rolling_return_{horizon}"].iloc[-1])
                    if f"rolling_return_{horizon}" in rolling.columns and not rolling.empty
                    else None
                )
                for horizon in ("1m", "3m", "6m", "12m")
            }

            return PerformanceMetricsResponse(
                ticker=norm,
                start_date=clean_date_str(prices.index[0]) or "",
                end_date=clean_date_str(prices.index[-1]) or "",
                trading_days=clean_int(summary["trading_days"]) or len(prices),
                return_observations=clean_int(summary["return_observations"]) or len(rets),
                cumulative_total_return=clean_float(summary["cumulative_total_return"]),
                cagr=clean_float(summary["cagr"]),
                annualized_volatility=clean_float(
                    float(rets.std(ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR))
                    if len(rets) >= 2
                    else None
                ),
                mean_daily_return=clean_float(summary["arithmetic_mean_daily_return"]),
                median_daily_return=clean_float(float(rets.median()) if not rets.empty else None),
                annualized_arithmetic_return=clean_float(summary["annualized_arithmetic_return"]),
                geometric_mean_daily_return=clean_float(summary["geometric_mean_daily_return"]),
                ytd_return=clean_float(summary["ytd_return"]),
                best_day_date=clean_date_str(summary["best_day_date"]),
                best_day_return=clean_float(summary["best_day_return"]),
                worst_day_date=clean_date_str(summary["worst_day_date"]),
                worst_day_return=clean_float(summary["worst_day_return"]),
                positive_day_pct=clean_float(summary["positive_day_pct"]),
                average_gain=clean_float(summary["average_gain"]),
                average_loss=clean_float(summary["average_loss"]),
                gain_loss_ratio=clean_float(summary["gain_loss_ratio"]),
                period_returns=period_returns,
            )

        return self.db_provider.run(_query)

    def get_risk(
        self,
        ticker: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> RiskMetricsResponse:
        """Compute volatility, efficiency ratios, tail risk, and drawdown metrics."""
        start_iso, end_iso = validate_date_range(start_date, end_date)
        norm_req = validate_ticker(ticker)
        key = make_cached_key("analytics:risk", norm_req, start_iso, end_iso)
        return cache_get_or_compute(
            self.cache, key, self._compute_risk, norm_req, start_date, end_date
        )

    def _compute_risk(
        self,
        ticker: str,
        start_date: date | None,
        end_date: date | None,
    ) -> RiskMetricsResponse:
        def _query(store: DuckDBMarketStore) -> RiskMetricsResponse:
            norm, prices = self._load_price_series(store, ticker, start_date, end_date)
            rets = compute_simple_returns(prices)
            rf_daily, rf_source = self._load_aligned_rf(store, rets.index)

            risk = compute_risk_metrics(rets)
            eff = compute_efficiency_metrics(prices, rets, rf_daily=rf_daily)

            return RiskMetricsResponse(
                ticker=norm,
                risk_free_source=rf_source,
                risk_free_coverage_pct=clean_float(eff["rf_coverage_pct"]) or 0.0,
                start_date=clean_date_str(prices.index[0]) or "",
                end_date=clean_date_str(prices.index[-1]) or "",
                sharpe_ratio=clean_float(eff["sharpe_ratio"]),
                sortino_ratio=clean_float(eff["sortino_ratio"]),
                calmar_ratio=clean_float(eff["calmar_ratio"]),
                annualized_volatility=clean_float(risk["annualized_volatility"]),
                downside_volatility=clean_float(risk["downside_volatility"]),
                upside_volatility=clean_float(risk["upside_volatility"]),
                max_drawdown=clean_float(risk["max_drawdown"]),
                max_drawdown_date=clean_date_str(risk["max_drawdown_date"]),
                average_drawdown=clean_float(risk["average_drawdown"]),
                average_underwater_drawdown=clean_float(risk["average_underwater_drawdown"]),
                longest_drawdown_days=clean_int(risk["longest_drawdown_days"]) or 0,
                max_recovery_days=clean_int(risk["max_recovery_days"]),
                pct_time_underwater=clean_float(risk["pct_time_underwater"]),
                var_90=clean_float(risk["var_90"]),
                var_95=clean_float(risk["var_95"]),
                var_99=clean_float(risk["var_99"]),
                cvar_90=clean_float(risk["cvar_90"]),
                cvar_95=clean_float(risk["cvar_95"]),
                cvar_99=clean_float(risk["cvar_99"]),
                worst_5d_return=clean_float(risk["worst_5d_return"]),
                worst_20d_return=clean_float(risk["worst_20d_return"]),
                current_vol_percentile=clean_float(risk["current_vol_percentile"]),
            )

        return self.db_provider.run(_query)

    def get_benchmark(
        self,
        ticker: str,
        *,
        benchmark: str = "SPY",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> BenchmarkMetricsResponse:
        """Compute CAPM beta, Jensen's alpha, tracking error, IR, and up/down capture."""
        start_iso, end_iso = validate_date_range(start_date, end_date)
        norm_ticker = validate_ticker(ticker)
        norm_bench = validate_ticker(benchmark)
        key = make_cached_key("analytics:benchmark", norm_ticker, norm_bench, start_iso, end_iso)
        return cache_get_or_compute(
            self.cache, key, self._compute_benchmark, norm_ticker, norm_bench, start_date, end_date
        )

    def _compute_benchmark(
        self,
        ticker: str,
        benchmark: str,
        start_date: date | None,
        end_date: date | None,
    ) -> BenchmarkMetricsResponse:
        def _query(store: DuckDBMarketStore) -> BenchmarkMetricsResponse:
            norm_asset, asset_prices = self._load_price_series(store, ticker, start_date, end_date)
            norm_bench, bench_prices = self._load_price_series(
                store, benchmark, start_date, end_date
            )
            asset_rets = compute_simple_returns(asset_prices)
            bench_rets = compute_simple_returns(bench_prices)
            rf_daily, rf_source = self._load_aligned_rf(store, asset_rets.index)
            if rf_daily is None:
                raise InvalidRequestError(
                    "Risk-free rate data is required to compute CAPM beta and Jensen's alpha."
                )

            metrics = compute_benchmark_metrics(
                asset_rets,
                bench_rets,
                rf_daily=rf_daily,
                is_benchmark=(norm_asset == norm_bench),
            )
            aligned_dates = asset_rets.index.intersection(bench_rets.index)
            return BenchmarkMetricsResponse(
                ticker=norm_asset,
                benchmark=norm_bench,
                risk_free_source=rf_source,
                start_date=clean_date_str(aligned_dates[0]) if len(aligned_dates) else "",
                end_date=clean_date_str(aligned_dates[-1]) if len(aligned_dates) else "",
                aligned_observations=clean_int(metrics["aligned_observations"]) or 0,
                beta=clean_float(metrics["beta"]),
                jensens_alpha=clean_float(metrics["jensens_alpha"]),
                correlation=clean_float(metrics["benchmark_correlation"]),
                tracking_error=clean_float(metrics["tracking_error"]),
                information_ratio=clean_float(metrics["information_ratio"]),
                relative_cumulative_return=clean_float(metrics["relative_cumulative_return"]),
                annualized_excess_return_vs_benchmark=clean_float(
                    metrics["annualized_excess_return_vs_benchmark"]
                ),
                downside_beta=clean_float(metrics["downside_beta"]),
                upside_beta=clean_float(metrics["upside_beta"]),
                downside_correlation=clean_float(metrics["downside_correlation"]),
                upside_correlation=clean_float(metrics["upside_correlation"]),
            )

        return self.db_provider.run(_query)

    def get_correlation(
        self,
        *,
        tickers: list[str] | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        rolling_window: int | None = None,
    ) -> CorrelationMatrixResponse:
        """Compute daily return Pearson & Spearman correlations and optional rolling series."""
        start_iso, end_iso = validate_date_range(start_date, end_date)
        norm_list = [validate_ticker(t) for t in tickers] if tickers else None
        if rolling_window is not None and (rolling_window < 5 or rolling_window > 252):
            raise InvalidRequestError(
                "Query parameter 'rolling_window' must be between 5 and 252 trading days."
            )

        key = make_cached_key(
            "analytics:corr",
            ",".join(norm_list) if norm_list else "ALL",
            start_iso,
            end_iso,
            rolling_window,
        )
        return cache_get_or_compute(
            self.cache,
            key,
            self._compute_correlation,
            norm_list,
            start_date,
            end_date,
            rolling_window,
        )

    def _compute_correlation(
        self,
        tickers: list[str] | None,
        start_date: date | None,
        end_date: date | None,
        rolling_window: int | None,
    ) -> CorrelationMatrixResponse:
        def _query(store: DuckDBMarketStore) -> CorrelationMatrixResponse:
            avail = store.get_data_availability(tickers)
            available_tickers = [str(t) for t in avail["ticker"].tolist()]
            if tickers:
                missing = [t for t in tickers if t not in available_tickers]
                if missing:
                    raise ResourceNotFoundError(
                        f"Unknown ticker(s): {', '.join(missing)}",
                    )
                selected = list(dict.fromkeys(tickers))
            else:
                selected = available_tickers

            if len(selected) < 2:
                raise InvalidRequestError(
                    "At least two distinct instruments are required for correlation analysis."
                )

            ret_cols: dict[str, pd.Series] = {}
            for t in selected:
                _, prices = self._load_price_series(store, t, start_date, end_date)
                ret_cols[t] = compute_simple_returns(prices)

            returns_wide = pd.DataFrame(ret_cols).dropna(how="any").sort_index()
            if len(returns_wide) < 2:
                raise InvalidRequestError("Insufficient overlapping return observations.")

            pearson_df, spearman_df = compute_return_correlation_matrices(returns_wide)
            pearson_map = {
                str(r): {str(c): clean_float(pearson_df.loc[r, c]) for c in pearson_df.columns}
                for r in pearson_df.index
            }
            spearman_map = {
                str(r): {str(c): clean_float(spearman_df.loc[r, c]) for c in spearman_df.columns}
                for r in spearman_df.index
            }

            rolling_series: list[RollingCorrelationPoint] | None = None
            if rolling_window is not None:
                roll_df = compute_rolling_pairwise_correlations(
                    returns_wide, windows=(rolling_window,)
                )
                roll_df = roll_df.dropna(how="all")
                rolling_series = [
                    RollingCorrelationPoint(
                        date=clean_date_str(idx) or "",
                        values={str(c): clean_float(row[c]) for c in roll_df.columns},
                    )
                    for idx, row in roll_df.iterrows()
                ]

            return CorrelationMatrixResponse(
                tickers=selected,
                start_date=clean_date_str(returns_wide.index[0]) or "",
                end_date=clean_date_str(returns_wide.index[-1]) or "",
                aligned_observations=int(len(returns_wide)),
                pearson=pearson_map,
                spearman=spearman_map,
                rolling_window_days=rolling_window,
                rolling_series=rolling_series,
            )

        return self.db_provider.run(_query)

    def get_drawdown(
        self,
        ticker: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        max_points: int = 500,
    ) -> DrawdownResponse:
        """Compute drawdown time series (downsampled cleanly) and distinct episodes."""
        if max_points < 20 or max_points > 5000:
            raise InvalidRequestError("Query parameter 'max_points' must be between 20 and 5000.")
        start_iso, end_iso = validate_date_range(start_date, end_date)
        norm_req = validate_ticker(ticker)
        key = make_cached_key("analytics:drawdown", norm_req, start_iso, end_iso, max_points)
        return cache_get_or_compute(
            self.cache, key, self._compute_drawdown, norm_req, start_date, end_date, max_points
        )

    def _compute_drawdown(
        self,
        ticker: str,
        start_date: date | None,
        end_date: date | None,
        max_points: int,
    ) -> DrawdownResponse:
        def _query(store: DuckDBMarketStore) -> DrawdownResponse:
            norm, prices = self._load_price_series(store, ticker, start_date, end_date)
            rets = compute_simple_returns(prices)
            dd_df = compute_drawdown_series(rets)
            episodes_df = extract_drawdown_episodes(dd_df)
            risk_summary = compute_risk_metrics(rets)

            total_obs = int(len(dd_df))
            if total_obs > max_points:
                indices = np.linspace(0, total_obs - 1, num=max_points, dtype=int).tolist()
                trough_pos = int(dd_df["drawdown"].idxmin())
                if trough_pos not in indices:
                    nearest_idx = min(
                        range(len(indices)), key=lambda i: abs(indices[i] - trough_pos)
                    )
                    indices[nearest_idx] = trough_pos
                sampled_df = dd_df.iloc[sorted(set(indices))]
            else:
                sampled_df = dd_df

            series = [
                DrawdownPoint(
                    date=clean_date_str(row["date"]) or "",
                    drawdown=clean_float(row["drawdown"]) or 0.0,
                    wealth_index=clean_float(row["wealth_index"]) or 1.0,
                    is_underwater=bool(row["is_underwater"]),
                    drawdown_duration_days=clean_int(row["drawdown_duration_days"]) or 0,
                )
                for _, row in sampled_df.iterrows()
            ]
            episodes = [
                DrawdownEpisodeItem(
                    episode_id=clean_int(row["episode_id"]) or 0,
                    peak_date=clean_date_str(row["peak_date"]) or "",
                    trough_date=clean_date_str(row["trough_date"]) or "",
                    recovery_date=clean_date_str(row.get("recovery_date")),
                    max_drawdown=clean_float(row["max_drawdown"]) or 0.0,
                    peak_to_trough_days=clean_int(row["peak_to_trough_days"]) or 0,
                    recovery_days=clean_int(row.get("recovery_days")),
                    total_duration_days=clean_int(row["total_duration_days"]) or 0,
                    recovered=bool(row["recovered"]),
                )
                for _, row in episodes_df.iterrows()
            ]

            return DrawdownResponse(
                ticker=norm,
                start_date=clean_date_str(dd_df["date"].iloc[0]) if total_obs else "",
                end_date=clean_date_str(dd_df["date"].iloc[-1]) if total_obs else "",
                total_observations=total_obs,
                returned_points=len(series),
                max_drawdown=clean_float(risk_summary["max_drawdown"]),
                max_drawdown_date=clean_date_str(risk_summary["max_drawdown_date"]),
                average_drawdown=clean_float(risk_summary["average_drawdown"]),
                longest_drawdown_days=clean_int(risk_summary["longest_drawdown_days"]) or 0,
                max_recovery_days=clean_int(risk_summary["max_recovery_days"]),
                pct_time_underwater=clean_float(risk_summary["pct_time_underwater"]),
                episodes=episodes,
                series=series,
            )

        return self.db_provider.run(_query)
