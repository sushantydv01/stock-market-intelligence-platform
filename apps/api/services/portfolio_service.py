"""FastAPI service layer bridging Milestone 7 portfolio endpoints and domain engine."""

from __future__ import annotations

import hashlib
import json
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
from apps.api.schemas.analytics import DrawdownEpisodeItem
from apps.api.schemas.common import clean_date_str, clean_float, clean_int
from apps.api.schemas.portfolios import (
    AssetAllocationBreakdownItem,
    PortfolioAnalyzeRequest,
    PortfolioAnalyzeResponse,
    PortfolioBenchmarkSummary,
    PortfolioCompareRequest,
    PortfolioCompareResponse,
    PortfolioComparisonItem,
    PortfolioMethodologyMetadata,
    PortfolioPerformanceSummary,
    PortfolioRiskSummary,
    PortfolioSeriesPoint,
    PortfolioValidationResponse,
    TickerCoverageItem,
)
from apps.api.services._helpers import validate_ticker

from market_intelligence.portfolio import (
    PortfolioAnalyticsBundle,
    PortfolioHoldingInput,
    RebalancingStrategy,
    align_portfolio_price_matrix,
    analyze_portfolio_performance,
    simulate_portfolio,
    validate_portfolio_inputs,
)
from market_intelligence.storage.duckdb_store import DuckDBMarketStore

REBALANCE_CONVENTIONS: dict[RebalancingStrategy, str] = {
    "buy_and_hold": (
        "Initial fractional units purchased at Adjusted Close on the first aligned trading day "
        "and held unchanged without automatic rebalancing."
    ),
    "monthly": (
        "Holdings marked to market daily and rebalanced to target weights at Adjusted Close on "
        "the first aligned trading day of each new calendar month."
    ),
    "quarterly": (
        "Holdings marked to market daily and rebalanced to target weights at Adjusted Close on "
        "the first aligned trading day of each new calendar quarter."
    ),
    "annual": (
        "Holdings marked to market daily and rebalanced to target weights at Adjusted Close on "
        "the first aligned trading day of each new calendar year."
    ),
}


def _downsample_positions(
    total_obs: int, max_points: int, trough_pos: int | None = None
) -> list[int]:
    if total_obs <= max_points:
        return list(range(total_obs))
    indices = np.linspace(0, total_obs - 1, num=max_points, dtype=int).tolist()
    if trough_pos is not None and 0 <= trough_pos < total_obs and trough_pos not in indices:
        nearest_idx = min(range(len(indices)), key=lambda i: abs(indices[i] - trough_pos))
        indices[nearest_idx] = trough_pos
    return sorted(set(indices))


def _request_cache_hash(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class PortfolioService:
    """Service orchestrating portfolio validation, simulation, risk, and comparison."""

    def __init__(self, db_provider: ReadOnlyDuckDBProvider, cache: TTLCache) -> None:
        self.db_provider = db_provider
        self.cache = cache

    def validate(self, req: PortfolioAnalyzeRequest) -> PortfolioValidationResponse:
        """Validate portfolio weights, tickers, calendar coverage, and benchmark availability."""
        pairs = [(a.ticker, a.weight) for a in req.allocations]
        total_weight = float(sum(a.weight for a in req.allocations))
        errors: list[str] = []
        warnings: list[str] = []

        # Validate ticker syntax & basic business rules cleanly without crashing
        norm_tickers: list[str] = []
        for a in req.allocations:
            try:
                norm_tickers.append(validate_ticker(a.ticker))
            except InvalidRequestError as exc:
                errors.append(exc.message)

        norm_bench = "SPY"
        try:
            norm_bench = validate_ticker(req.benchmark)
        except InvalidRequestError as exc:
            errors.append(exc.message)

        try:
            holdings, _, norm_bench = validate_portfolio_inputs(
                pairs,
                initial_capital=req.initial_capital,
                strategy=req.rebalancing_strategy,
                start_date=req.start_date,
                end_date=req.end_date,
                benchmark=req.benchmark,
            )
            norm_tickers = [h.ticker for h in holdings]
        except ValueError as exc:
            errors.append(str(exc))

        def _query_validation(store: DuckDBMarketStore) -> PortfolioValidationResponse:
            avail = store.get_data_availability()
            avail_set = set(avail["ticker"].astype(str).tolist()) if not avail.empty else set()
            unknown = [t for t in dict.fromkeys(norm_tickers) if t not in avail_set]
            for t in unknown:
                errors.append(f"Ticker '{t}' is not present in curated market data.")

            bench_present = norm_bench in avail_set
            if not bench_present:
                warnings.append(
                    f"Benchmark ticker '{norm_bench}' is unavailable in curated storage; "
                    "benchmark-relative analytics will be omitted."
                )

            known_tickers = [t for t in dict.fromkeys(norm_tickers) if t in avail_set]
            if errors or not known_tickers:
                return PortfolioValidationResponse(
                    valid=False,
                    errors=list(dict.fromkeys(errors)),
                    warnings=warnings,
                    tickers=norm_tickers,
                    total_weight=total_weight,
                    requested_start_date=clean_date_str(req.start_date),
                    requested_end_date=clean_date_str(req.end_date),
                    benchmark=norm_bench,
                    benchmark_available=bench_present,
                )

            prices_df = store.get_market_prices(
                known_tickers,
                start_date=clean_date_str(req.start_date),
                end_date=clean_date_str(req.end_date),
            )
            try:
                panel = align_portfolio_price_matrix(
                    prices_df,
                    known_tickers,
                    start_date=req.start_date,
                    end_date=req.end_date,
                )
                if panel.excluded_dates:
                    warnings.append(
                        f"{len(panel.excluded_dates)} session(s) with incomplete asset "
                        "coverage were excluded rather than forward-filled."
                    )
                if panel.common_trading_days < 20:
                    warnings.append(
                        f"Short evaluation window ({panel.common_trading_days} common sessions); "
                        "rolling 20d/60d metrics require longer histories."
                    )

                cov_items = [
                    TickerCoverageItem(
                        ticker=c.ticker,
                        available=c.available,
                        earliest_date=clean_date_str(c.earliest_date),
                        latest_date=clean_date_str(c.latest_date),
                        rows_in_window=c.rows_in_window,
                        missing_dates_in_union=c.missing_dates_in_union,
                    )
                    for c in panel.ticker_coverage
                ]
                return PortfolioValidationResponse(
                    valid=True,
                    errors=[],
                    warnings=warnings,
                    tickers=known_tickers,
                    total_weight=total_weight,
                    requested_start_date=clean_date_str(req.start_date),
                    requested_end_date=clean_date_str(req.end_date),
                    effective_start_date=clean_date_str(panel.effective_start_date),
                    effective_end_date=clean_date_str(panel.effective_end_date),
                    common_trading_days=panel.common_trading_days,
                    union_trading_days=panel.union_trading_days,
                    excluded_dates_count=len(panel.excluded_dates),
                    excluded_dates_sample=[d.isoformat() for d in panel.excluded_dates[:10]],
                    benchmark=norm_bench,
                    benchmark_available=bench_present,
                    ticker_coverage=cov_items,
                )
            except ValueError as exc:
                errors.append(str(exc))
                return PortfolioValidationResponse(
                    valid=False,
                    errors=list(dict.fromkeys(errors)),
                    warnings=warnings,
                    tickers=known_tickers,
                    total_weight=total_weight,
                    requested_start_date=clean_date_str(req.start_date),
                    requested_end_date=clean_date_str(req.end_date),
                    benchmark=norm_bench,
                    benchmark_available=bench_present,
                )

        return self.db_provider.run(_query_validation)

    def analyze(self, req: PortfolioAnalyzeRequest) -> PortfolioAnalyzeResponse:
        """Simulate and analyze a single validated hypothetical portfolio (cached)."""
        key = make_cached_key("portfolio:analyze", _request_cache_hash(req.model_dump(mode="json")))
        return cache_get_or_compute(self.cache, key, self._compute_analyze, req)

    def _validate_and_load_inputs(
        self,
        store: DuckDBMarketStore,
        allocations: list[tuple[str, float]],
        *,
        initial_capital: float,
        strategy: str,
        start_date: date | None,
        end_date: date | None,
        benchmark: str,
    ) -> tuple[list[PortfolioHoldingInput], RebalancingStrategy, str, pd.DataFrame, pd.DataFrame]:
        for t, _ in allocations:
            validate_ticker(t)
        validate_ticker(benchmark)

        try:
            holdings, typed_strategy, norm_bench = validate_portfolio_inputs(
                allocations,
                initial_capital=initial_capital,
                strategy=strategy,
                start_date=start_date,
                end_date=end_date,
                benchmark=benchmark,
            )
        except ValueError as exc:
            raise InvalidRequestError(str(exc)) from exc

        tickers = [h.ticker for h in holdings]
        avail = store.get_data_availability()
        avail_set = set(avail["ticker"].astype(str).tolist()) if not avail.empty else set()
        missing = [t for t in tickers if t not in avail_set]
        if missing:
            raise ResourceNotFoundError(
                f"Unknown portfolio ticker(s): {', '.join(missing)}.",
            )

        query_tickers = list(
            dict.fromkeys([*tickers, *([norm_bench] if norm_bench in avail_set else [])])
        )
        prices_df = store.get_market_prices(
            query_tickers,
            start_date=clean_date_str(start_date),
            end_date=clean_date_str(end_date),
        )
        rf_df = store.get_risk_free_rates()
        return holdings, typed_strategy, norm_bench, prices_df, rf_df

    def _compute_analyze(self, req: PortfolioAnalyzeRequest) -> PortfolioAnalyzeResponse:
        pairs = [(a.ticker, a.weight) for a in req.allocations]

        def _query(store: DuckDBMarketStore) -> PortfolioAnalyzeResponse:
            holdings, strategy, norm_bench, prices_df, rf_df = self._validate_and_load_inputs(
                store,
                pairs,
                initial_capital=req.initial_capital,
                strategy=req.rebalancing_strategy,
                start_date=req.start_date,
                end_date=req.end_date,
                benchmark=req.benchmark,
            )
            tickers = [h.ticker for h in holdings]
            try:
                panel = align_portfolio_price_matrix(
                    prices_df, tickers, start_date=req.start_date, end_date=req.end_date
                )
            except ValueError as exc:
                raise InvalidRequestError(str(exc)) from exc

            sim = simulate_portfolio(
                panel.adj_close_wide,
                holdings,
                initial_capital=req.initial_capital,
                strategy=strategy,
            )
            bench_series = self._extract_benchmark_series(prices_df, norm_bench)
            bundle = analyze_portfolio_performance(
                sim,
                rf_df=rf_df,
                benchmark_prices=bench_series,
                benchmark_ticker=norm_bench,
            )

            warnings: list[str] = []
            if panel.excluded_dates:
                warnings.append(
                    f"{len(panel.excluded_dates)} session(s) with incomplete asset coverage "
                    "were excluded cleanly without forward-filling."
                )
            validation = PortfolioValidationResponse(
                valid=True,
                errors=[],
                warnings=warnings,
                tickers=tickers,
                total_weight=float(sum(h.target_weight for h in holdings)),
                requested_start_date=clean_date_str(req.start_date),
                requested_end_date=clean_date_str(req.end_date),
                effective_start_date=clean_date_str(panel.effective_start_date),
                effective_end_date=clean_date_str(panel.effective_end_date),
                common_trading_days=panel.common_trading_days,
                union_trading_days=panel.union_trading_days,
                excluded_dates_count=len(panel.excluded_dates),
                excluded_dates_sample=[d.isoformat() for d in panel.excluded_dates[:10]],
                benchmark=norm_bench,
                benchmark_available=bundle.benchmark_available,
                ticker_coverage=[
                    TickerCoverageItem(
                        ticker=c.ticker,
                        available=c.available,
                        earliest_date=clean_date_str(c.earliest_date),
                        latest_date=clean_date_str(c.latest_date),
                        rows_in_window=c.rows_in_window,
                        missing_dates_in_union=c.missing_dates_in_union,
                    )
                    for c in panel.ticker_coverage
                ],
            )

            return PortfolioAnalyzeResponse(
                portfolio_name=req.name or "Hypothetical Portfolio",
                initial_capital=sim.initial_capital,
                effective_start_date=clean_date_str(panel.effective_start_date) or "",
                effective_end_date=clean_date_str(panel.effective_end_date) or "",
                common_trading_days=panel.common_trading_days,
                excluded_dates_count=len(panel.excluded_dates),
                validation=validation,
                performance=self._format_performance(bundle),
                risk=self._format_risk(bundle),
                benchmark=self._format_benchmark(bundle, norm_bench),
                allocations=self._format_allocations(bundle),
                episodes=self._format_episodes(bundle),
                series=self._format_series(bundle, req.max_points),
                methodology=PortfolioMethodologyMetadata(
                    rebalancing_strategy=strategy,
                    rebalancing_convention=REBALANCE_CONVENTIONS[strategy],
                    rebalance_count=sim.rebalance_count,
                    rebalance_dates_sample=[d.isoformat() for d in sim.rebalance_dates[:24]],
                    total_turnover=sim.total_turnover,
                    reconciliation_dollar_diff=sim.reconciliation_dollar_diff,
                    reconciliation_return_diff=sim.reconciliation_return_diff,
                ),
            )

        return self.db_provider.run(_query)

    def compare(self, req: PortfolioCompareRequest) -> PortfolioCompareResponse:
        """Compare multiple allocations over identical aligned dates, capital, and strategy."""
        key = make_cached_key("portfolio:compare", _request_cache_hash(req.model_dump(mode="json")))
        return cache_get_or_compute(self.cache, key, self._compute_compare, req)

    def _compute_compare(self, req: PortfolioCompareRequest) -> PortfolioCompareResponse:
        def _query(store: DuckDBMarketStore) -> PortfolioCompareResponse:
            validate_ticker(req.benchmark)
            avail = store.get_data_availability()
            avail_set = set(avail["ticker"].astype(str).tolist()) if not avail.empty else set()

            validated_configs: list[tuple[str, list[PortfolioHoldingInput]]] = []
            all_tickers: list[str] = []
            typed_strategy: RebalancingStrategy = req.rebalancing_strategy
            norm_bench = req.benchmark.strip().upper()

            seen_names: set[str] = set()
            for p in req.portfolios:
                clean_name = p.name.strip()
                if clean_name in seen_names:
                    raise InvalidRequestError(
                        f"Duplicate portfolio comparison name '{clean_name}'."
                    )
                seen_names.add(clean_name)
                pairs = [(a.ticker, a.weight) for a in p.allocations]
                for t, _ in pairs:
                    validate_ticker(t)
                try:
                    holdings, typed_strategy, norm_bench = validate_portfolio_inputs(
                        pairs,
                        initial_capital=req.initial_capital,
                        strategy=req.rebalancing_strategy,
                        start_date=req.start_date,
                        end_date=req.end_date,
                        benchmark=req.benchmark,
                    )
                except ValueError as exc:
                    raise InvalidRequestError(f"Portfolio '{clean_name}': {exc}") from exc
                validated_configs.append((clean_name, holdings))
                for h in holdings:
                    if h.ticker not in avail_set:
                        raise ResourceNotFoundError(f"Unknown ticker '{h.ticker}'.")
                    if h.ticker not in all_tickers:
                        all_tickers.append(h.ticker)

            query_tickers = list(
                dict.fromkeys([*all_tickers, *([norm_bench] if norm_bench in avail_set else [])])
            )
            prices_df = store.get_market_prices(
                query_tickers,
                start_date=clean_date_str(req.start_date),
                end_date=clean_date_str(req.end_date),
            )
            rf_df = store.get_risk_free_rates()

            # Align union of ALL constituent tickers so all compared portfolios use IDENTICAL dates!
            try:
                common_panel = align_portfolio_price_matrix(
                    prices_df,
                    all_tickers,
                    start_date=req.start_date,
                    end_date=req.end_date,
                )
            except ValueError as exc:
                raise InvalidRequestError(str(exc)) from exc

            bench_series = self._extract_benchmark_series(prices_df, norm_bench)
            items: list[PortfolioComparisonItem] = []
            first_bundle: PortfolioAnalyticsBundle | None = None

            for p_name, holdings in validated_configs:
                sim = simulate_portfolio(
                    common_panel.adj_close_wide[[h.ticker for h in holdings]],
                    holdings,
                    initial_capital=req.initial_capital,
                    strategy=typed_strategy,
                )
                bundle = analyze_portfolio_performance(
                    sim,
                    rf_df=rf_df,
                    benchmark_prices=bench_series,
                    benchmark_ticker=norm_bench,
                )
                if first_bundle is None:
                    first_bundle = bundle

                val_series = sim.value_series
                pos = _downsample_positions(len(val_series), req.max_points)
                sampled_vals = [
                    {
                        "date": clean_date_str(val_series.index[idx]) or "",
                        "value": round(float(val_series.iloc[idx]), 2),
                        "index": round(
                            float(val_series.iloc[idx] / sim.initial_capital * 100.0), 4
                        ),
                    }
                    for idx in pos
                ]
                bench_summary = self._format_benchmark(bundle, norm_bench)
                items.append(
                    PortfolioComparisonItem(
                        name=p_name,
                        allocations=self._format_allocations(bundle),
                        performance=self._format_performance(bundle),
                        risk=self._format_risk(bundle),
                        benchmark_relative_return=bench_summary.relative_cumulative_return,
                        value_series=sampled_vals,
                    )
                )

            assert first_bundle is not None
            return PortfolioCompareResponse(
                initial_capital=req.initial_capital,
                rebalancing_strategy=typed_strategy,
                benchmark=norm_bench,
                effective_start_date=clean_date_str(common_panel.effective_start_date) or "",
                effective_end_date=clean_date_str(common_panel.effective_end_date) or "",
                common_trading_days=common_panel.common_trading_days,
                excluded_dates_count=len(common_panel.excluded_dates),
                benchmark_summary=self._format_benchmark(first_bundle, norm_bench),
                portfolios=items,
            )

        return self.db_provider.run(_query)

    @staticmethod
    def _extract_benchmark_series(prices_df: pd.DataFrame, benchmark: str) -> pd.Series | None:
        sub = prices_df[prices_df["ticker"] == benchmark].sort_values("date", kind="mergesort")
        if sub.empty:
            return None
        s = pd.Series(
            pd.to_numeric(sub["adj_close"], errors="coerce").to_numpy(dtype="float64"),
            index=pd.to_datetime(sub["date"]),
        ).dropna()
        return s

    @staticmethod
    def _format_performance(bundle: PortfolioAnalyticsBundle) -> PortfolioPerformanceSummary:
        sim = bundle.simulation
        ret = bundle.return_summary
        risk = bundle.risk_summary
        return PortfolioPerformanceSummary(
            initial_value=sim.initial_capital,
            latest_value=sim.latest_value,
            absolute_gain_loss=sim.absolute_gain_loss,
            cumulative_return=sim.cumulative_return,
            cagr=clean_float(ret.get("cagr")),
            annualized_arithmetic_return=clean_float(ret.get("annualized_arithmetic_return")),
            annualized_volatility=clean_float(risk.get("annualized_volatility")),
            best_day_date=clean_date_str(ret.get("best_day_date")),
            best_day_return=clean_float(ret.get("best_day_return")),
            worst_day_date=clean_date_str(ret.get("worst_day_date")),
            worst_day_return=clean_float(ret.get("worst_day_return")),
            positive_day_pct=clean_float(ret.get("positive_day_pct")),
            max_drawdown=clean_float(risk.get("max_drawdown")),
            max_drawdown_date=clean_date_str(risk.get("max_drawdown_date")),
            max_recovery_days=clean_int(risk.get("max_recovery_days")),
            longest_drawdown_days=clean_int(risk.get("longest_drawdown_days")) or 0,
        )

    @staticmethod
    def _format_risk(bundle: PortfolioAnalyticsBundle) -> PortfolioRiskSummary:
        r = bundle.risk_summary
        eff = bundle.efficiency_summary
        return PortfolioRiskSummary(
            risk_free_source=bundle.risk_free_source,
            risk_free_coverage_pct=bundle.risk_free_coverage_pct,
            sharpe_ratio=clean_float(eff.get("sharpe_ratio")),
            sortino_ratio=clean_float(eff.get("sortino_ratio")),
            calmar_ratio=clean_float(eff.get("calmar_ratio")),
            treynor_ratio=clean_float(eff.get("treynor_ratio")),
            annualized_volatility=clean_float(r.get("annualized_volatility")),
            downside_volatility=clean_float(r.get("downside_volatility")),
            upside_volatility=clean_float(r.get("upside_volatility")),
            var_90=clean_float(r.get("var_90")),
            var_95=clean_float(r.get("var_95")),
            var_99=clean_float(r.get("var_99")),
            cvar_90=clean_float(r.get("cvar_90")),
            cvar_95=clean_float(r.get("cvar_95")),
            cvar_99=clean_float(r.get("cvar_99")),
            worst_5d_return=clean_float(r.get("worst_5d_return")),
            worst_20d_return=clean_float(r.get("worst_20d_return")),
            max_drawdown=clean_float(r.get("max_drawdown")),
            average_drawdown=clean_float(r.get("average_drawdown")),
            pct_time_underwater=clean_float(r.get("pct_time_underwater")),
            current_vol_percentile=clean_float(r.get("current_vol_percentile")),
        )

    @staticmethod
    def _format_benchmark(
        bundle: PortfolioAnalyticsBundle, benchmark_ticker: str
    ) -> PortfolioBenchmarkSummary:
        if not bundle.benchmark_available or not bundle.benchmark_return_summary:
            return PortfolioBenchmarkSummary(benchmark=benchmark_ticker, available=False)
        b_ret = bundle.benchmark_return_summary
        b_risk = bundle.benchmark_risk_summary or {}
        rel = bundle.benchmark_relative or {}
        return PortfolioBenchmarkSummary(
            benchmark=benchmark_ticker,
            available=True,
            latest_value=clean_float(bundle.benchmark_value_series.iloc[-1]),
            cumulative_return=clean_float(b_ret.get("cumulative_total_return")),
            cagr=clean_float(b_ret.get("cagr")),
            annualized_volatility=clean_float(b_risk.get("annualized_volatility")),
            max_drawdown=clean_float(b_risk.get("max_drawdown")),
            relative_cumulative_return=clean_float(rel.get("relative_cumulative_return")),
            annualized_excess_return_vs_benchmark=clean_float(
                rel.get("annualized_excess_return_vs_benchmark")
            ),
            beta=clean_float(rel.get("beta")),
            jensens_alpha=clean_float(rel.get("jensens_alpha")),
            correlation=clean_float(rel.get("benchmark_correlation")),
            tracking_error=clean_float(rel.get("tracking_error")),
            information_ratio=clean_float(rel.get("information_ratio")),
        )

    @staticmethod
    def _format_allocations(
        bundle: PortfolioAnalyticsBundle,
    ) -> list[AssetAllocationBreakdownItem]:
        return [
            AssetAllocationBreakdownItem(
                ticker=a.ticker,
                target_weight=a.target_weight,
                current_weight=a.current_weight,
                weight_drift=a.weight_drift,
                initial_units=a.initial_units,
                latest_units=a.latest_units,
                initial_value=a.initial_value,
                latest_value=a.latest_value,
                asset_cumulative_return=a.asset_cumulative_return,
                contribution_dollar=a.contribution_dollar,
                contribution_return=a.contribution_return,
                contribution_share_of_gain=clean_float(a.contribution_share_of_gain),
            )
            for a in bundle.simulation.allocations
        ]

    @staticmethod
    def _format_episodes(bundle: PortfolioAnalyticsBundle) -> list[DrawdownEpisodeItem]:
        return [
            DrawdownEpisodeItem(
                episode_id=clean_int(r["episode_id"]) or 0,
                peak_date=clean_date_str(r["peak_date"]) or "",
                trough_date=clean_date_str(r["trough_date"]) or "",
                recovery_date=clean_date_str(r.get("recovery_date")),
                max_drawdown=clean_float(r["max_drawdown"]) or 0.0,
                peak_to_trough_days=clean_int(r["peak_to_trough_days"]) or 0,
                recovery_days=clean_int(r.get("recovery_days")),
                total_duration_days=clean_int(r["total_duration_days"]) or 0,
                recovered=bool(r["recovered"]),
            )
            for _, r in bundle.drawdown_episodes_df.iterrows()
        ]

    @staticmethod
    def _format_series(
        bundle: PortfolioAnalyticsBundle, max_points: int
    ) -> list[PortfolioSeriesPoint]:
        vals = bundle.simulation.value_series
        init_cap = bundle.simulation.initial_capital
        # Drawdown series starts at day 1 (returns index), day 0 has drawdown 0.0 cleanly
        dd_map: dict[pd.Timestamp, float] = {vals.index[0]: 0.0}
        if not bundle.drawdown_df.empty:
            dd_dates = pd.to_datetime(bundle.drawdown_df["date"])
            dd_vals = bundle.drawdown_df["drawdown"].astype(float)
            dd_map.update(zip(dd_dates, dd_vals, strict=False))

        trough_pos = None
        if not bundle.drawdown_df.empty:
            trough_dt = pd.Timestamp(
                bundle.drawdown_df.loc[int(bundle.drawdown_df["drawdown"].idxmin()), "date"]
            )
            if trough_dt in vals.index:
                trough_pos = int(vals.index.get_loc(trough_dt))

        indices = _downsample_positions(len(vals), max_points, trough_pos=trough_pos)
        roll_bench = bundle.rolling_benchmark_60d
        corr_col = "rolling_corr_60d" if "rolling_corr_60d" in roll_bench.columns else None

        points: list[PortfolioSeriesPoint] = []
        for idx in indices:
            ts = pd.Timestamp(vals.index[idx])
            pv = float(vals.iloc[idx])
            bv = (
                clean_float(bundle.benchmark_value_series.loc[ts])
                if bundle.benchmark_available and ts in bundle.benchmark_value_series.index
                else None
            )
            rv = (
                clean_float(bundle.rolling_vol_20d.loc[ts])
                if ts in bundle.rolling_vol_20d.index
                else None
            )
            rc = (
                clean_float(roll_bench.loc[ts, corr_col])
                if corr_col and ts in roll_bench.index
                else None
            )
            points.append(
                PortfolioSeriesPoint(
                    date=clean_date_str(ts) or "",
                    portfolio_value=round(pv, 2),
                    benchmark_value=round(bv, 2) if bv is not None else None,
                    portfolio_index=round((pv / init_cap) * 100.0, 4),
                    benchmark_index=round((bv / init_cap) * 100.0, 4) if bv is not None else None,
                    drawdown=clean_float(dd_map.get(ts, 0.0)) or 0.0,
                    rolling_vol_20d=rv,
                    rolling_corr_60d=rc,
                )
            )
        return points
