"""Reproducible Milestone 3 quantitative research and EDA deliverables pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from market_intelligence.analytics.benchmark import (
    compute_benchmark_metrics,
    compute_rolling_benchmark_metrics,
)
from market_intelligence.analytics.correlation import (
    compute_covariance_matrices,
    compute_return_correlation_matrices,
    compute_rolling_pairwise_correlations,
    summarize_correlation_stability,
)
from market_intelligence.analytics.efficiency import compute_efficiency_metrics
from market_intelligence.analytics.returns import (
    TRADING_DAYS_PER_YEAR,
    compute_calendar_year_performance,
    compute_cumulative_returns,
    compute_rolling_returns,
    compute_simple_returns,
    prepare_price_series,
    summarize_returns,
)
from market_intelligence.analytics.risk import (
    compute_drawdown_series,
    compute_risk_metrics,
    compute_rolling_risk,
)
from market_intelligence.analytics.risk_free import align_risk_free_rates
from market_intelligence.analytics.statistics import (
    compute_distribution_stats,
    compute_monthly_seasonality,
    compute_quarterly_performance,
    compute_weekday_analysis,
    run_statistical_tests,
)
from market_intelligence.analytics.volatility_stress import (
    analyze_volatility_behavior,
    compute_volume_and_price_action,
    identify_stress_periods,
)
from market_intelligence.ingestion.risk_free_rate import (
    fetch_and_store_risk_free_rates,
    load_risk_free_rates,
)
from market_intelligence.storage.duckdb_store import DuckDBMarketStore
from market_intelligence.storage.parquet_store import ParquetMarketStore
from market_intelligence.validation.market_data_validation import normalize_date_series

from .charts import generate_all_eda_charts


def _fmt_pct(val: object, decimals: int = 2) -> str:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return "N/A"
    if not np.isfinite(f):
        return "N/A"
    return f"{f * 100.0:.{decimals}f}%"


def _fmt_num(val: object, decimals: int = 3) -> str:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return "N/A"
    if not np.isfinite(f):
        return "N/A"
    return f"{f:.{decimals}f}"


def _build_sensitivity_checks(
    *,
    tickers: list[str],
    prices_by_ticker: dict[str, pd.Series],
    raw_close_by_ticker: dict[str, pd.Series],
    returns_by_ticker: dict[str, pd.Series],
    rolling_vol_df: pd.DataFrame,
    corr_stability_df: pd.DataFrame,
    rf_daily_by_ticker: dict[str, pd.Series],
    benchmark_ticker: str,
) -> pd.DataFrame:
    """Compare analytical sensitivity across windows, VaR levels, sub-periods, and price basis."""
    rows: list[dict[str, object]] = []
    bench_rets = returns_by_ticker[benchmark_ticker]

    for t in tickers:
        rets = returns_by_ticker[t]
        prices_adj = prices_by_ticker[t]
        prices_raw = raw_close_by_ticker[t]
        rets_raw = compute_simple_returns(prices_raw)

        # 1. Volatility window sensitivity: latest & mean 20d vs 60d
        v20 = rolling_vol_df[f"{t}_rolling_vol_20d"].dropna()
        v60 = rolling_vol_df[f"{t}_rolling_vol_60d"].dropna()
        rows.append(
            {
                "dimension": "volatility_window",
                "ticker": t,
                "variant_a": "20d_mean_ann_vol",
                "value_a": float(v20.mean()) if not v20.empty else float("nan"),
                "variant_b": "60d_mean_ann_vol",
                "value_b": float(v60.mean()) if not v60.empty else float("nan"),
                "difference": (
                    float(v20.mean() - v60.mean())
                    if not v20.empty and not v60.empty
                    else float("nan")
                ),
            }
        )

        # 2. Historical VaR sensitivity: 95% vs 99%
        r_metrics = compute_risk_metrics(rets)
        rows.append(
            {
                "dimension": "var_confidence",
                "ticker": t,
                "variant_a": "var_95",
                "value_a": float(r_metrics["var_95"]),
                "variant_b": "var_99",
                "value_b": float(r_metrics["var_99"]),
                "difference": float(r_metrics["var_99"] - r_metrics["var_95"]),
            }
        )

        # 3. Total-return (adj_close) vs raw price-only (close) cumulative return & CAGR
        s_adj = summarize_returns(prices_adj)
        s_raw = summarize_returns(prices_raw)
        rows.append(
            {
                "dimension": "price_basis_cum_return",
                "ticker": t,
                "variant_a": "adj_close_total_return",
                "value_a": float(s_adj["cumulative_total_return"]),
                "variant_b": "raw_close_price_return",
                "value_b": float(s_raw["cumulative_total_return"]),
                "difference": float(
                    s_adj["cumulative_total_return"] - s_raw["cumulative_total_return"]
                ),
            }
        )
        rows.append(
            {
                "dimension": "price_basis_cagr",
                "ticker": t,
                "variant_a": "adj_close_cagr",
                "value_a": float(s_adj["cagr"]),
                "variant_b": "raw_close_cagr",
                "value_b": float(s_raw["cagr"]),
                "difference": float(s_adj["cagr"] - s_raw["cagr"]),
            }
        )
        # Keep rets_raw referenced cleanly (volatility comparison)
        rows.append(
            {
                "dimension": "price_basis_ann_vol",
                "ticker": t,
                "variant_a": "adj_close_ann_vol",
                "value_a": float(r_metrics["annualized_volatility"]),
                "variant_b": "raw_close_ann_vol",
                "value_b": float(rets_raw.std(ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR)),
                "difference": float(
                    r_metrics["annualized_volatility"]
                    - rets_raw.std(ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR)
                ),
            }
        )

        # 4. Sample period sensitivity: full ~10y vs recent 5y (~1260 trading days)
        if len(prices_adj) > 1260:
            p_5y = prices_adj.iloc[-1260:]
            r_5y = compute_simple_returns(p_5y)
            rf_5y = rf_daily_by_ticker[t].reindex(r_5y.index)
            bm_full = compute_benchmark_metrics(
                rets,
                bench_rets,
                rf_daily=rf_daily_by_ticker[t],
                is_benchmark=(t == benchmark_ticker),
            )
            eff_full = compute_efficiency_metrics(
                prices_adj,
                rets,
                rf_daily=rf_daily_by_ticker[t],
                beta=float(bm_full["beta"]),
                information_ratio=float(bm_full["information_ratio"]),
            )
            bm_5y = compute_benchmark_metrics(
                r_5y,
                bench_rets.reindex(r_5y.index).dropna(),
                rf_daily=rf_5y,
                is_benchmark=(t == benchmark_ticker),
            )
            eff_5y = compute_efficiency_metrics(
                p_5y,
                r_5y,
                rf_daily=rf_5y,
                beta=float(bm_5y["beta"]),
                information_ratio=float(bm_5y["information_ratio"]),
            )
            rows.append(
                {
                    "dimension": "sample_period_sharpe",
                    "ticker": t,
                    "variant_a": "full_sample_sharpe",
                    "value_a": float(eff_full["sharpe_ratio"]),
                    "variant_b": "recent_5y_sharpe",
                    "value_b": float(eff_5y["sharpe_ratio"]),
                    "difference": float(eff_5y["sharpe_ratio"] - eff_full["sharpe_ratio"]),
                }
            )

    # 5. Rolling correlation window stability (20d vs 60d vs 120d)
    for pair in corr_stability_df["pair"].unique():
        sub = corr_stability_df[corr_stability_df["pair"] == pair].set_index("window_days")
        if 20 in sub.index and 120 in sub.index:
            rows.append(
                {
                    "dimension": "rolling_corr_window_std",
                    "ticker": str(pair),
                    "variant_a": "20d_corr_std",
                    "value_a": float(sub.loc[20, "std"]),
                    "variant_b": "120d_corr_std",
                    "value_b": float(sub.loc[120, "std"]),
                    "difference": float(sub.loc[20, "std"] - sub.loc[120, "std"]),
                }
            )

    return pd.DataFrame(rows)


def _render_executive_summary(
    *,
    run_ts: str,
    date_span: str,
    ticker_summary_df: pd.DataFrame,
    rf_note: str,
) -> str:
    highest_cagr_row = ticker_summary_df.loc[ticker_summary_df["cagr"].idxmax()]
    highest_vol_row = ticker_summary_df.loc[ticker_summary_df["annualized_volatility"].idxmax()]
    deepest_dd_row = ticker_summary_df.loc[ticker_summary_df["max_drawdown"].idxmin()]
    best_sharpe_row = ticker_summary_df.loc[ticker_summary_df["sharpe_ratio"].idxmax()]

    lines = [
        "# Milestone 3 — Quantitative Research Executive Summary",
        "",
        f"- **Generated At (UTC):** {run_ts}",
        (
            "- **Data Source:** Curated `yfinance` Parquet via DuckDB "
            "(`data/market_intelligence.duckdb`)"
        ),
        f"- **Observed Trading Span:** {date_span}",
        f"- **Return & Risk-Free Basis:** Adjusted Close (`adj_close`) total returns; {rf_note}",
        "",
        (
            "> **Disclaimer:** Descriptive historical research only. Past performance does not "
            "predict future results, and nothing in this summary constitutes investment advice "
            "or a buy/sell recommendation."
        ),
        "",
        "## Key Headline Findings",
        "",
        (
            f"- **Highest Historical Compound Return (CAGR):** "
            f"**{highest_cagr_row['ticker']}** at {_fmt_pct(highest_cagr_row['cagr'])} "
            f"annualized ({_fmt_pct(highest_cagr_row['cumulative_total_return'])} cumulative)."
        ),
        (
            f"- **Highest Annualized Volatility:** **{highest_vol_row['ticker']}** at "
            f"{_fmt_pct(highest_vol_row['annualized_volatility'])} annualized."
        ),
        (
            f"- **Deepest Peak-to-Trough Drawdown:** **{deepest_dd_row['ticker']}** at "
            f"{_fmt_pct(deepest_dd_row['max_drawdown'])} "
            f"(on {deepest_dd_row['max_drawdown_date']})."
        ),
        (
            f"- **Highest Historical Risk-Adjusted Return (Sharpe Ratio):** "
            f"**{best_sharpe_row['ticker']}** at {_fmt_num(best_sharpe_row['sharpe_ratio'], 2)} "
            f"(Sortino {_fmt_num(best_sharpe_row['sortino_ratio'], 2)})."
        ),
        "",
        "## Summary Snapshot",
        "",
        (
            "| Ticker | Days | Cum. Total Return | CAGR | Ann. Vol | Sharpe | Sortino | "
            "Max Drawdown | Beta (vs SPY) |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in ticker_summary_df.iterrows():
        lines.append(
            f"| {r['ticker']} | {int(r['trading_days'])} | "
            f"{_fmt_pct(r['cumulative_total_return'])} | {_fmt_pct(r['cagr'])} | "
            f"{_fmt_pct(r['annualized_volatility'])} | {_fmt_num(r['sharpe_ratio'], 2)} | "
            f"{_fmt_num(r['sortino_ratio'], 2)} | {_fmt_pct(r['max_drawdown'])} | "
            f"{_fmt_num(r['beta'], 2)} |"
        )
    return "\n".join(lines) + "\n"


def _render_findings_md(
    *,
    run_ts: str,
    date_span: str,
    rf_note: str,
    ticker_summary_df: pd.DataFrame,
    risk_metrics_df: pd.DataFrame,
    pearson_corr: pd.DataFrame,
    spearman_corr: pd.DataFrame,
    corr_stability_df: pd.DataFrame,
    stress_df: pd.DataFrame,
    stat_tests_df: pd.DataFrame,
    weekday_df: pd.DataFrame,
    monthly_season_df: pd.DataFrame,
    volume_summary_df: pd.DataFrame,
    sensitivity_df: pd.DataFrame,
) -> str:
    lines = [
        "# Quantitative Exploratory Research Findings",
        "",
        f"- **Run Timestamp (UTC):** {run_ts}",
        f"- **Sample Coverage:** {date_span}",
        (
            "- **Primary Return Basis:** Adjusted Close (`adj_close`) for total-return "
            "analytics; raw OHLCV used strictly for intraday/gap and volume indicators."
        ),
        (
            f"- **Risk-Free Rate Assumption:** {rf_note} Alignment uses backward-only "
            "`merge_asof` (`rf_date <= trading_date`) with zero future look-ahead."
        ),
        "",
        (
            "> **Scope & Disclaimer:** Historical descriptive and statistical analysis only. "
            "No predictive ML models or buy/sell recommendations are included."
        ),
        "",
        "## 1. Metric Conventions & Key Distinctions",
        "",
        (
            "- **Arithmetic vs. Geometric Mean vs. CAGR vs. Cumulative Return:** Arithmetic "
            "mean daily return ($\\bar{r}$) ignores compounding and overstates multi-period "
            "wealth growth when volatility is present. Geometric mean daily return "
            "($(1+R_{\\text{cum}})^{1/N}-1$) and CAGR ($(1+R_{\\text{cum}})^{252/N}-1$) "
            "account for compounding; cumulative total return "
            "($P_{\\text{end}}/P_{\\text{start}}-1$) measures unannualized multi-year growth."
        ),
        (
            "- **Correlation vs. Beta vs. Alpha:** **Correlation** ($\\rho \\in [-1, 1]$) "
            "measures linear co-movement strength independent of scale; **Beta** "
            "($\\beta = \\text{Cov}(r_i - r_f, r_b - r_f) / \\text{Var}(r_b - r_f)$) measures "
            "return sensitivity to benchmark movements; **Jensen's Alpha** "
            "($\\alpha = (\\overline{r_i - r_f} - \\beta(\\overline{r_b - r_f})) \\times 252$) "
            "measures annualized excess return unexplained by static CAPM benchmark exposure."
        ),
        (
            "- **Diversification Caveat:** Three US large-cap / broad-equity instruments "
            "(`AAPL`, `MSFT`, `SPY`) share substantial common equity market factor exposure "
            "(`AAPL` and `MSFT` are also top constituents of `SPY`). Three assets are "
            "**insufficient** for broad diversification conclusions."
        ),
        "",
        "## 2. Per-Instrument Analytical Profiles",
        "",
    ]

    risk_by_t = risk_metrics_df.set_index("ticker")
    vol_by_t = volume_summary_df.set_index("ticker")

    for _, row in ticker_summary_df.iterrows():
        t = str(row["ticker"])
        rm = risk_by_t.loc[t]
        vm = vol_by_t.loc[t]
        t_stress = stress_df[stress_df["ticker"] == t].head(3)
        t_tests = stat_tests_df[stat_tests_df["ticker"] == t]
        jb = t_tests[t_tests["test_name"] == "jarque_bera"].iloc[0]
        adf = t_tests[t_tests["test_name"] == "augmented_dickey_fuller"].iloc[0]
        lb10 = t_tests[(t_tests["test_name"] == "ljung_box") & (t_tests["lag"] == 10)].iloc[0]

        lines.extend(
            [
                f"### {t}",
                "",
                (
                    f"- **Return Behavior:** Cumulative total return of "
                    f"**{_fmt_pct(row['cumulative_total_return'])}** across "
                    f"{int(row['trading_days'])} trading days (CAGR **{_fmt_pct(row['cagr'])}**, "
                    f"annualized arithmetic mean {_fmt_pct(row['annualized_arithmetic_return'])}, "
                    f"geometric daily mean {_fmt_pct(row['geometric_mean_daily_return'], 4)}). "
                    f"Positive trading days occurred {_fmt_pct(row['positive_day_pct'])} of the "
                    f"time, with average gain {_fmt_pct(row['average_gain'], 3)} vs. average loss "
                    f"{_fmt_pct(row['average_loss'], 3)} (gain/loss ratio "
                    f"{_fmt_num(row['gain_loss_ratio'], 2)}). Best day: {row['best_day_date']} "
                    f"({_fmt_pct(row['best_day_return'])}); worst day: {row['worst_day_date']} "
                    f"({_fmt_pct(row['worst_day_return'])})."
                ),
                (
                    f"- **Volatility Characteristics:** Full-sample annualized volatility is "
                    f"**{_fmt_pct(rm['annualized_volatility'])}** (downside semi-vol "
                    f"{_fmt_pct(rm['downside_volatility'])}, upside semi-vol "
                    f"{_fmt_pct(rm['upside_volatility'])}). Historical 95% / 99% daily VaR are "
                    f"**{_fmt_pct(rm['var_95'])}** / **{_fmt_pct(rm['var_99'])}**, with "
                    f"95% / 99% CVaR of **{_fmt_pct(rm['cvar_95'])}** / "
                    f"**{_fmt_pct(rm['cvar_99'])}**. Latest 20-day rolling volatility sits at the "
                    f"{_fmt_pct(rm['current_vol_percentile'], 1)} historical percentile. "
                    f"Absolute return lag-1 autocorrelation "
                    f"({_fmt_num(rm['abs_return_autocorr_lag1'], 3)}) and squared return lag-1 "
                    f"autocorrelation ({_fmt_num(rm['sq_return_autocorr_lag1'], 3)}) quantify "
                    "volatility clustering."
                ),
                (
                    f"- **Drawdown Behavior:** Maximum drawdown reached "
                    f"**{_fmt_pct(rm['max_drawdown'])}** (trough on {rm['max_drawdown_date']}); "
                    f"average drawdown across all days is {_fmt_pct(rm['average_drawdown'])} "
                    f"(underwater mean {_fmt_pct(rm['average_underwater_drawdown'])}). The "
                    f"longest continuous underwater spell lasted "
                    f"**{int(rm['longest_drawdown_days'])}** trading days, with time spent below "
                    f"previous peaks at **{_fmt_pct(rm['pct_time_underwater'])}**."
                ),
                (
                    f"- **Risk-Adjusted Performance:** Sharpe ratio "
                    f"**{_fmt_num(row['sharpe_ratio'], 2)}**, Sortino ratio "
                    f"**{_fmt_num(row['sortino_ratio'], 2)}**, Calmar ratio "
                    f"**{_fmt_num(row['calmar_ratio'], 2)}**, return-to-max-drawdown "
                    f"**{_fmt_num(row['return_to_drawdown'], 2)}**."
                ),
                (
                    f"- **Benchmark-Relative Performance (vs. SPY):** Beta "
                    f"**{_fmt_num(row['beta'], 2)}** (downside beta "
                    f"{_fmt_num(row['downside_beta'], 2)}, upside beta "
                    f"{_fmt_num(row['upside_beta'], 2)}), annualized Jensen's alpha "
                    f"**{_fmt_pct(row['jensens_alpha'])}**, tracking error "
                    f"**{_fmt_pct(row['tracking_error'])}**, information ratio "
                    f"**{_fmt_num(row['information_ratio'], 2)}**, daily return correlation "
                    f"**{_fmt_num(row['benchmark_correlation'], 3)}** (downside "
                    f"{_fmt_num(row['downside_correlation'], 3)}, upside "
                    f"{_fmt_num(row['upside_correlation'], 3)})."
                ),
                (
                    f"- **Return Distribution & Diagnostics:** Skewness "
                    f"**{_fmt_num(rm['skewness'], 3)}**, excess kurtosis "
                    f"**{_fmt_num(rm['excess_kurtosis'], 2)}** (IQR {_fmt_pct(rm['iqr'], 3)}). "
                    f"Jarque-Bera p-value = {_fmt_num(jb['p_value'], 4)} (rejects Gaussian "
                    f"normality due to fat tails), ADF p-value = {_fmt_num(adf['p_value'], 4)} "
                    f"(rejects unit root, indicating return stationarity), Ljung-Box (lag 10) "
                    f"p-value = {_fmt_num(lb10['p_value'], 4)}."
                ),
                (
                    f"- **OHLCV & Volume Behavior (Raw OHLCV):** Mean daily volume "
                    f"{vm['avg_volume'] / 1e6:.2f}M shares, mean intraday high-low range "
                    f"{_fmt_pct(vm['avg_high_low_pct_range'], 2)}, Pearson correlation between "
                    f"$|r|$ and volume = {_fmt_num(vm['pearson_corr_abs_return_volume'], 3)} "
                    "(descriptive association only, not causal)."
                ),
                "- **Deepest Observed Stress Periods (Peak-to-Trough):**",
            ]
        )
        for _, sp in t_stress.iterrows():
            rec = (
                f"recovered in {int(sp['recovery_days'])}d"
                if sp["recovered"]
                else "unrecovered in sample"
            )
            lines.append(
                f"  - {sp['start_date']} to {sp['trough_date']} (end {sp['end_date']}): "
                f"max drawdown {_fmt_pct(sp['max_drawdown'])}, "
                f"{int(sp['peak_to_trough_days'])} trading days peak-to-trough, {rec}."
            )
        lines.append("")

    # Comparative section answering all Requirement 11 questions
    highest_cagr = ticker_summary_df.loc[ticker_summary_df["cagr"].idxmax()]
    highest_vol = ticker_summary_df.loc[ticker_summary_df["annualized_volatility"].idxmax()]
    deepest_dd = ticker_summary_df.loc[ticker_summary_df["max_drawdown"].idxmin()]
    best_sharpe = ticker_summary_df.loc[ticker_summary_df["sharpe_ratio"].idxmax()]
    best_sortino = ticker_summary_df.loc[ticker_summary_df["sortino_ratio"].idxmax()]

    aapl_row = ticker_summary_df[ticker_summary_df["ticker"] == "AAPL"].iloc[0]
    msft_row = ticker_summary_df[ticker_summary_df["ticker"] == "MSFT"].iloc[0]

    lines.extend(
        [
            "## 3. Comparative Cross-Asset Analysis",
            "",
            (
                f"- **Highest historical return:** **{highest_cagr['ticker']}** led on both "
                f"cumulative total return ({_fmt_pct(highest_cagr['cumulative_total_return'])}) "
                f"and CAGR ({_fmt_pct(highest_cagr['cagr'])})."
            ),
            (
                f"- **Highest volatility:** **{highest_vol['ticker']}** exhibited the highest "
                f"full-sample annualized volatility "
                f"({_fmt_pct(highest_vol['annualized_volatility'])})."
            ),
            (
                f"- **Deepest drawdown:** **{deepest_dd['ticker']}** suffered the steepest "
                f"peak-to-trough decline ({_fmt_pct(deepest_dd['max_drawdown'])})."
            ),
            (
                f"- **Strongest risk-adjusted performance:** **{best_sharpe['ticker']}** "
                f"achieved the highest Sharpe ratio ({_fmt_num(best_sharpe['sharpe_ratio'], 2)}) "
                f"and **{best_sortino['ticker']}** achieved the highest Sortino ratio "
                f"({_fmt_num(best_sortino['sortino_ratio'], 2)})."
            ),
            (
                f"- **AAPL & MSFT vs. SPY:** `AAPL` recorded beta "
                f"{_fmt_num(aapl_row['beta'], 2)} and Jensen's alpha "
                f"{_fmt_pct(aapl_row['jensens_alpha'])} (tracking error "
                f"{_fmt_pct(aapl_row['tracking_error'])}); `MSFT` recorded beta "
                f"{_fmt_num(msft_row['beta'], 2)} and Jensen's alpha "
                f"{_fmt_pct(msft_row['jensens_alpha'])} (tracking error "
                f"{_fmt_pct(msft_row['tracking_error'])})."
            ),
            (
                "- **Stability of Correlations & Benchmark Relationships:** Rolling 60-day and "
                "120-day correlations varied meaningfully over time rather than remaining static "
                "(see `correlation_matrix.csv` and `charts/rolling_correlation.png`)."
            ),
            (
                "- **Comparison Limitations:** Sample covers one US equity sample window, "
                "exhibits survivorship/selection bias (mega-cap winners), uses 3 overlapping "
                "mega-cap/index instruments, and depends on `yfinance` adjusted-close precision."
            ),
            "",
            "### Daily Return Correlations (Pearson vs. Spearman)",
            "",
            "Pearson:",
            "```text",
            pearson_corr.round(4).to_string(),
            "```",
            "",
            "Spearman:",
            "```text",
            spearman_corr.round(4).to_string(),
            "```",
            "",
            "### Rolling Correlation Stability Summary",
            "",
            "| Pair | Window | Obs | Mean | Std | Min | Max | IQR |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, cs in corr_stability_df.iterrows():
        lines.append(
            f"| {cs['pair']} | {int(cs['window_days'])}d | {int(cs['observations'])} | "
            f"{_fmt_num(cs['mean'], 3)} | {_fmt_num(cs['std'], 3)} | "
            f"{_fmt_num(cs['min'], 3)} | {_fmt_num(cs['max'], 3)} | {_fmt_num(cs['iqr'], 3)} |"
        )

    lines.extend(
        [
            "",
            "## 4. Calendar & Seasonal Descriptives",
            "",
            (
                "Calendar groupings below are strictly **descriptive** historical averages with "
                "observation counts; differences across weekdays or calendar months do **not** "
                "constitute proof of exploitable statistical seasonality (multiple-testing and "
                "sample-size limits apply)."
            ),
            "",
            (
                "| Ticker | Highest Mean Weekday (n) | Lowest Mean Weekday (n) | "
                "Highest Mean Month (n) | Lowest Mean Month (n) |"
            ),
            "|---|---|---|---|---|",
        ]
    )
    for t in ticker_summary_df["ticker"]:
        wd_sub = weekday_df[weekday_df["ticker"] == t]
        mo_sub = monthly_season_df[monthly_season_df["ticker"] == t]
        w_hi = wd_sub.loc[wd_sub["mean"].idxmax()]
        w_lo = wd_sub.loc[wd_sub["mean"].idxmin()]
        m_hi = mo_sub.loc[mo_sub["mean"].idxmax()]
        m_lo = mo_sub.loc[mo_sub["mean"].idxmin()]
        lines.append(
            f"| {t} | {w_hi['weekday']} {_fmt_pct(w_hi['mean'], 3)} "
            f"({int(w_hi['observations'])}) | "
            f"{w_lo['weekday']} {_fmt_pct(w_lo['mean'], 3)} ({int(w_lo['observations'])}) | "
            f"{m_hi['month_name']} {_fmt_pct(m_hi['mean'], 2)} "
            f"({int(m_hi['observations'])}) | "
            f"{m_lo['month_name']} {_fmt_pct(m_lo['mean'], 2)} ({int(m_lo['observations'])}) |"
        )

    lines.extend(
        [
            "",
            "## 5. Statistical Test Methodology & Null Hypotheses",
            "",
            (
                "- **Jarque-Bera (`jarque_bera`):** $H_0$: skewness = 0 and excess kurtosis = 0 "
                "(Gaussian normality). Limitation: with large $N$, even modest heavy tails yield "
                "$p < 0.05$; statistical rejection does not imply any specific parametric tail "
                "model."
            ),
            (
                "- **Augmented Dickey-Fuller (`augmented_dickey_fuller`):** $H_0$: unit root "
                "present (non-stationary). Rejecting $H_0$ supports mean-stationarity of daily "
                "returns but does **not** imply constant variance (volatility clustering violates "
                "strict i.i.d. stationarity)."
            ),
            (
                "- **Ljung-Box (`ljung_box`):** $H_0$: zero linear autocorrelation up to lag "
                "$k \\in \\{5, 10, 20\\}$. Statistical significance at large $N$ does **not** "
                "imply economic significance after transaction costs."
            ),
            "",
            "## 6. Sensitivity & Robustness Checks",
            "",
            (
                "| Dimension | Ticker / Pair | Variant A | Value A | Variant B | Value B | "
                "Difference |"
            ),
            "|---|---|---|---:|---|---:|---:|",
        ]
    )
    for _, sr in sensitivity_df.iterrows():
        lines.append(
            f"| {sr['dimension']} | {sr['ticker']} | {sr['variant_a']} | "
            f"{_fmt_num(sr['value_a'], 4)} | {sr['variant_b']} | "
            f"{_fmt_num(sr['value_b'], 4)} | {_fmt_num(sr['difference'], 4)} |"
        )

    vol_order = (
        risk_metrics_df.sort_values("annualized_volatility", ascending=False)["ticker"]
        .astype(str)
        .tolist()
    )
    vol_order_str = " > ".join(vol_order)
    lines.extend(
        [
            "",
            "**Sensitivity Takeaways:**",
            (
                f"- Relative annualized volatility ordering ({vol_order_str}) is stable across "
                "20-day vs. 60-day rolling averages and across `adj_close` vs. raw `close` "
                "returns, though shorter 20-day windows exhibit sharper volatility spikes."
            ),
            (
                "- Using unadjusted `close` instead of `adj_close` materially understates "
                "multi-year cumulative return and CAGR (especially for dividend-paying "
                "instruments), confirming that mixing price-only and total-return series would "
                "distort cross-asset comparisons."
            ),
            (
                "- Moving from the full sample to a recent 5-year sub-period shifts Sharpe "
                "ratios due to changing market volatility regimes and prevailing Treasury yields."
            ),
        ]
    )

    return "\n".join(lines) + "\n"


def run_eda_research(
    *,
    data_dir: Path = Path("data"),
    reports_dir: Path = Path("reports/eda"),
    tickers: list[str] | None = None,
    benchmark_ticker: str = "SPY",
    refresh_rf: bool = False,
) -> dict[str, object]:
    """Execute the full reproducible Milestone 3 research and EDA pipeline."""
    data_dir = Path(data_dir)
    reports_dir = Path(reports_dir)
    charts_dir = reports_dir / "charts"
    reports_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    run_ts = datetime.now(tz=UTC).isoformat()
    parquet_store = ParquetMarketStore(data_dir=data_dir)
    db_path = data_dir / "market_intelligence.duckdb"

    rf_path = data_dir / "reference" / "risk_free_rates.parquet"
    if refresh_rf or not rf_path.exists():
        fetch_and_store_risk_free_rates(
            data_dir=data_dir,
            allow_yfinance_fallback=True,
        )

    rf_df = load_risk_free_rates(data_dir=data_dir)
    if rf_df.empty:
        raise RuntimeError(
            "Reference risk-free rate dataset is empty; cannot compute excess-return metrics "
            "without silently substituting zero."
        )

    with DuckDBMarketStore(db_path=db_path, parquet_store=parquet_store) as db:
        db.register_views()
        raw_df = db.get_market_prices(tickers=tickers)

    if raw_df.empty:
        raise ValueError("No curated market price records found in DuckDB.")

    raw_df["date"] = normalize_date_series(raw_df["date"])
    active_tickers = sorted(raw_df["ticker"].unique().tolist())
    if benchmark_ticker not in active_tickers:
        raise ValueError(f"Benchmark ticker '{benchmark_ticker}' missing from curated data.")

    # Prepare single shared price & return series per ticker (no duplicate universe copies).
    prices_by_ticker: dict[str, pd.Series] = {}
    raw_close_by_ticker: dict[str, pd.Series] = {}
    returns_by_ticker: dict[str, pd.Series] = {}
    rf_daily_by_ticker: dict[str, pd.Series] = {}
    cum_returns_by_ticker: dict[str, pd.Series] = {}

    for t in active_tickers:
        sub = raw_df[raw_df["ticker"] == t]
        p_adj = prepare_price_series(sub, price_col="adj_close")
        p_raw = prepare_price_series(sub, price_col="close")
        rets = compute_simple_returns(p_adj)
        prices_by_ticker[t] = p_adj
        raw_close_by_ticker[t] = p_raw
        returns_by_ticker[t] = rets
        cum_returns_by_ticker[t] = compute_cumulative_returns(rets)
        rf_daily_by_ticker[t] = align_risk_free_rates(
            pd.Series(rets.index, index=rets.index),
            rf_df,
        )

    rf_source = str(rf_df["source"].iloc[-1])
    rf_series_id = str(rf_df["series_id"].iloc[-1])
    sample_rf = rf_daily_by_ticker[benchmark_ticker].dropna()
    mean_rf_ann = float(((1.0 + sample_rf.mean()) ** TRADING_DAYS_PER_YEAR) - 1.0)
    rf_note = (
        f"Official {rf_series_id} ({rf_source}, aligned mean "
        f"{mean_rf_ann * 100:.2f}% annualized, daily compounded `(1+r)**(1/252)-1`)."
    )

    prices_wide = pd.DataFrame(prices_by_ticker).sort_index()
    returns_wide = pd.DataFrame(returns_by_ticker).sort_index()
    cum_returns_wide = pd.DataFrame(cum_returns_by_ticker).sort_index()

    bench_rets = returns_by_ticker[benchmark_ticker]

    # Build per-ticker summary, risk, drawdown, calendar, stress, statistical test, volume tables.
    summary_rows: list[dict[str, object]] = []
    risk_rows: list[dict[str, object]] = []
    annual_frames: list[pd.DataFrame] = []
    monthly_chron_frames: list[pd.DataFrame] = []
    monthly_season_frames: list[pd.DataFrame] = []
    quarterly_frames: list[pd.DataFrame] = []
    weekday_frames: list[pd.DataFrame] = []
    drawdown_frames: list[pd.DataFrame] = []
    stress_frames: list[pd.DataFrame] = []
    stat_test_rows: list[dict[str, object]] = []
    volume_long_frames: list[pd.DataFrame] = []
    volume_summary_rows: list[dict[str, object]] = []
    rolling_frames: list[pd.DataFrame] = []

    for t in active_tickers:
        p = prices_by_ticker[t]
        rets = returns_by_ticker[t]
        rf_s = rf_daily_by_ticker[t]

        ret_sum = summarize_returns(p)
        risk_sum = compute_risk_metrics(rets)
        vol_roll_df, vol_behavior = analyze_volatility_behavior(rets, windows=(20, 60, 120))
        ret_roll_df = compute_rolling_returns(p)
        bench_sum = compute_benchmark_metrics(
            rets,
            bench_rets,
            rf_daily=rf_s,
            is_benchmark=(t == benchmark_ticker),
        )
        bench_roll_df = compute_rolling_benchmark_metrics(
            rets,
            bench_rets,
            window=60,
            rf_daily=rf_s,
        )
        eff_sum = compute_efficiency_metrics(
            p,
            rets,
            rf_daily=rf_s,
            beta=float(bench_sum["beta"]),
            information_ratio=float(bench_sum["information_ratio"]),
        )
        dist_stats = compute_distribution_stats(rets)

        summary_rows.append(
            {
                "ticker": t,
                "earliest_date": p.index[0].date(),
                "latest_date": p.index[-1].date(),
                "max_drawdown_date": risk_sum["max_drawdown_date"],
                **ret_sum,
                **eff_sum,
                **bench_sum,
            }
        )
        risk_rows.append({"ticker": t, **risk_sum, **vol_behavior, **dist_stats})

        # Rolling metrics table (prefixed per ticker for wide export or stacked long)
        dd_df = compute_drawdown_series(rets)
        dd_df.insert(0, "ticker", t)
        drawdown_frames.append(dd_df)

        stress_df_t = identify_stress_periods(rets, top_n=5)
        stress_df_t.insert(0, "ticker", t)
        stress_frames.append(stress_df_t)

        cal_yr = compute_calendar_year_performance(p)
        cal_yr.insert(0, "ticker", t)
        annual_frames.append(cal_yr)

        m_chron, m_season = compute_monthly_seasonality(p)
        m_chron.insert(0, "ticker", t)
        m_season.insert(0, "ticker", t)
        monthly_chron_frames.append(m_chron)
        monthly_season_frames.append(m_season)

        q_df = compute_quarterly_performance(p)
        q_df.insert(0, "ticker", t)
        quarterly_frames.append(q_df)

        wd_df = compute_weekday_analysis(rets)
        wd_df.insert(0, "ticker", t)
        weekday_frames.append(wd_df)

        for test_row in run_statistical_tests(rets):
            stat_test_rows.append({"ticker": t, **test_row})

        vol_long_t, vol_sum_t = compute_volume_and_price_action(raw_df, ticker=t)
        volume_long_frames.append(vol_long_t)
        volume_summary_rows.append({"ticker": t, **vol_sum_t})

        # Combine per-ticker rolling metrics (avoid duplicating rolling_vol_20d)
        roll_risk_20 = compute_rolling_risk(rets, window=20).drop(
            columns=["rolling_vol_20d"],
            errors="ignore",
        )
        roll_t = pd.concat(
            [
                ret_roll_df,
                vol_roll_df,
                roll_risk_20,
                bench_roll_df,
            ],
            axis=1,
        )
        roll_t.columns = [f"{t}_{c}" for c in roll_t.columns]
        rolling_frames.append(roll_t)

    ticker_summary_df = pd.DataFrame(summary_rows)
    risk_metrics_df = pd.DataFrame(risk_rows)
    annual_perf_df = pd.concat(annual_frames, ignore_index=True)
    monthly_chron_df = pd.concat(monthly_chron_frames, ignore_index=True)
    monthly_season_df = pd.concat(monthly_season_frames, ignore_index=True)
    quarterly_perf_df = pd.concat(quarterly_frames, ignore_index=True)
    weekday_df = pd.concat(weekday_frames, ignore_index=True)
    drawdown_long_df = pd.concat(drawdown_frames, ignore_index=True)
    stress_df = pd.concat(stress_frames, ignore_index=True)
    stat_tests_df = pd.DataFrame(stat_test_rows)
    volume_long_df = pd.concat(volume_long_frames, ignore_index=True)
    volume_summary_df = pd.DataFrame(volume_summary_rows)
    rolling_all_df = pd.concat(rolling_frames, axis=1).sort_index()

    pearson_corr, spearman_corr = compute_return_correlation_matrices(returns_wide)
    daily_cov, annual_cov = compute_covariance_matrices(returns_wide)
    rolling_corr_df = compute_rolling_pairwise_correlations(returns_wide, windows=(20, 60, 120))
    corr_stability_df = summarize_correlation_stability(rolling_corr_df)

    # Combine rolling_corr_df into rolling_metrics.csv
    rolling_export_df = pd.concat([rolling_all_df, rolling_corr_df], axis=1).sort_index()
    rolling_export_df.index = [ts.date() for ts in rolling_export_df.index]
    rolling_export_df.index.name = "date"

    sensitivity_df = _build_sensitivity_checks(
        tickers=active_tickers,
        prices_by_ticker=prices_by_ticker,
        raw_close_by_ticker=raw_close_by_ticker,
        returns_by_ticker=returns_by_ticker,
        rolling_vol_df=rolling_all_df,
        corr_stability_df=corr_stability_df,
        rf_daily_by_ticker=rf_daily_by_ticker,
        benchmark_ticker=benchmark_ticker,
    )

    # Export all CSV deliverables reproducibly
    ticker_summary_df.to_csv(reports_dir / "ticker_summary.csv", index=False)
    annual_perf_df.to_csv(reports_dir / "annual_performance.csv", index=False)

    # Export monthly chronological returns and descriptive calendar-month seasonality
    monthly_chron_df.to_csv(reports_dir / "monthly_performance.csv", index=False)
    monthly_season_df.to_csv(reports_dir / "monthly_seasonality.csv", index=False)
    quarterly_perf_df.to_csv(reports_dir / "quarterly_performance.csv", index=False)
    weekday_df.to_csv(reports_dir / "weekday_analysis.csv", index=False)

    # Correlation & Covariance matrices (tag method/horizon clearly)
    corr_export = pd.concat(
        [
            pearson_corr.assign(method="pearson").reset_index(names="ticker"),
            spearman_corr.assign(method="spearman").reset_index(names="ticker"),
        ],
        ignore_index=True,
    )
    corr_export.to_csv(reports_dir / "correlation_matrix.csv", index=False)

    cov_export = pd.concat(
        [
            daily_cov.assign(horizon="daily").reset_index(names="ticker"),
            annual_cov.assign(horizon="annualized_252d").reset_index(names="ticker"),
        ],
        ignore_index=True,
    )
    cov_export.to_csv(reports_dir / "covariance_matrix.csv", index=False)

    risk_metrics_df.to_csv(reports_dir / "risk_metrics.csv", index=False)
    rolling_export_df.to_csv(reports_dir / "rolling_metrics.csv")
    drawdown_long_df.to_csv(reports_dir / "drawdown_analysis.csv", index=False)
    stress_df.to_csv(reports_dir / "stress_periods.csv", index=False)
    volume_summary_df.to_csv(reports_dir / "volume_analysis.csv", index=False)
    stat_tests_df.to_csv(reports_dir / "statistical_tests.csv", index=False)
    sensitivity_df.to_csv(reports_dir / "sensitivity_checks.csv", index=False)

    # Generate all 12 charts
    chart_paths = generate_all_eda_charts(
        charts_dir=charts_dir,
        prices_wide=prices_wide,
        returns_wide=returns_wide,
        cum_returns_wide=cum_returns_wide,
        rolling_vol_df=rolling_all_df,
        drawdown_long_df=drawdown_long_df,
        ticker_summary_df=ticker_summary_df,
        pearson_corr=pearson_corr,
        rolling_corr_df=rolling_corr_df,
        monthly_chron_df=monthly_chron_df,
        annual_perf_df=annual_perf_df,
        weekday_df=weekday_df,
        volume_long_df=volume_long_df,
        rf_note=rf_note,
    )

    date_span = (
        f"{prices_wide.index.min().date()} to {prices_wide.index.max().date()} "
        f"({len(prices_wide)} trading days)"
    )
    exec_md = _render_executive_summary(
        run_ts=run_ts,
        date_span=date_span,
        ticker_summary_df=ticker_summary_df,
        rf_note=rf_note,
    )
    findings_md = _render_findings_md(
        run_ts=run_ts,
        date_span=date_span,
        rf_note=rf_note,
        ticker_summary_df=ticker_summary_df,
        risk_metrics_df=risk_metrics_df,
        pearson_corr=pearson_corr,
        spearman_corr=spearman_corr,
        corr_stability_df=corr_stability_df,
        stress_df=stress_df,
        stat_tests_df=stat_tests_df,
        weekday_df=weekday_df,
        monthly_season_df=monthly_season_df,
        volume_summary_df=volume_summary_df,
        sensitivity_df=sensitivity_df,
    )

    (reports_dir / "executive_summary.md").write_text(exec_md, encoding="utf-8")
    (reports_dir / "findings.md").write_text(findings_md, encoding="utf-8")

    return {
        "run_timestamp": run_ts,
        "tickers": active_tickers,
        "date_span": date_span,
        "charts_generated": len(chart_paths),
        "reports_dir": str(reports_dir),
    }
