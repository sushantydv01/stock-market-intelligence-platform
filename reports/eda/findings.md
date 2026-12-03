# Quantitative Exploratory Research Findings

- **Run Timestamp (UTC):** 2026-12-03T15:38:30.612114+00:00
- **Sample Coverage:** 2016-12-05 to 2026-12-03 (2513 trading days)
- **Primary Return Basis:** Adjusted Close (`adj_close`) for total-return analytics; raw OHLCV used strictly for intraday/gap and volume indicators.
- **Risk-Free Rate Assumption:** Official DGS3MO (FRED, aligned mean 2.56% annualized, daily compounded `(1+r)**(1/252)-1`). Alignment uses backward-only `merge_asof` (`rf_date <= trading_date`) with zero future look-ahead.

> **Scope & Disclaimer:** Historical descriptive and statistical analysis only. No predictive ML models or buy/sell recommendations are included.

## 1. Metric Conventions & Key Distinctions

- **Arithmetic vs. Geometric Mean vs. CAGR vs. Cumulative Return:** Arithmetic mean daily return ($\bar{r}$) ignores compounding and overstates multi-period wealth growth when volatility is present. Geometric mean daily return ($(1+R_{\text{cum}})^{1/N}-1$) and CAGR ($(1+R_{\text{cum}})^{252/N}-1$) account for compounding; cumulative total return ($P_{\text{end}}/P_{\text{start}}-1$) measures unannualized multi-year growth.
- **Correlation vs. Beta vs. Alpha:** **Correlation** ($\rho \in [-1, 1]$) measures linear co-movement strength independent of scale; **Beta** ($\beta = \text{Cov}(r_i - r_f, r_b - r_f) / \text{Var}(r_b - r_f)$) measures return sensitivity to benchmark movements; **Jensen's Alpha** ($\alpha = (\overline{r_i - r_f} - \beta(\overline{r_b - r_f})) \times 252$) measures annualized excess return unexplained by static CAPM benchmark exposure.
- **Diversification Caveat:** Three US large-cap / broad-equity instruments (`AAPL`, `MSFT`, `SPY`) share substantial common equity market factor exposure (`AAPL` and `MSFT` are also top constituents of `SPY`). Three assets are **insufficient** for broad diversification conclusions.

## 2. Per-Instrument Analytical Profiles

### AAPL

- **Return Behavior:** Cumulative total return of **1282.75%** across 2513 trading days (CAGR **30.15%**, annualized arithmetic mean 30.62%, geometric daily mean 0.1046%). Positive trading days occurred 53.66% of the time, with average gain 1.297% vs. average loss -1.246% (gain/loss ratio 1.04). Best day: 2025-04-09 (15.33%); worst day: 2020-03-16 (-12.86%).
- **Volatility Characteristics:** Full-sample annualized volatility is **29.19%** (downside semi-vol 19.70%, upside semi-vol 21.61%). Historical 95% / 99% daily VaR are **-2.76%** / **-4.84%**, with 95% / 99% CVaR of **-4.20%** / **-6.69%**. Latest 20-day rolling volatility sits at the 31.0% historical percentile. Absolute return lag-1 autocorrelation (0.229) and squared return lag-1 autocorrelation (0.260) quantify volatility clustering.
- **Drawdown Behavior:** Maximum drawdown reached **-38.52%** (trough on 2019-01-03); average drawdown across all days is -8.04% (underwater mean -9.04%). The longest continuous underwater spell lasted **354** trading days, with time spent below previous peaks at **88.89%**.
- **Risk-Adjusted Performance:** Sharpe ratio **0.96**, Sortino ratio **1.42**, Calmar ratio **0.78**, return-to-max-drawdown **33.30**.
- **Benchmark-Relative Performance (vs. SPY):** Beta **1.18** (downside beta 1.15, upside beta 1.24), annualized Jensen's alpha **12.96%**, tracking error **20.01%**, information ratio **0.77**, daily return correlation **0.737** (downside 0.654, upside 0.632).
- **Return Distribution & Diagnostics:** Skewness **0.128**, excess kurtosis **6.79** (IQR 1.760%). Jarque-Bera p-value = 0.0000 (rejects Gaussian normality due to fat tails), ADF p-value = 0.0000 (rejects unit root, indicating return stationarity), Ljung-Box (lag 10) p-value = 0.0000.
- **OHLCV & Volume Behavior (Raw OHLCV):** Mean daily volume 91.72M shares, mean intraday high-low range 2.06%, Pearson correlation between $|r|$ and volume = 0.477 (descriptive association only, not causal).
- **Deepest Observed Stress Periods (Peak-to-Trough):**
  - 2018-10-03 to 2019-01-03 (end 2019-10-10): max drawdown -38.52%, 62 trading days peak-to-trough, recovered in 194d.
  - 2024-12-26 to 2025-04-08 (end 2025-10-20): max drawdown -33.36%, 69 trading days peak-to-trough, recovered in 134d.
  - 2020-02-12 to 2020-03-23 (end 2020-06-05): max drawdown -31.43%, 27 trading days peak-to-trough, recovered in 52d.

### MSFT

- **Return Behavior:** Cumulative total return of **770.01%** across 2513 trading days (CAGR **24.24%**, annualized arithmetic mean 25.60%, geometric daily mean 0.0862%). Positive trading days occurred 53.54% of the time, with average gain 1.225% vs. average loss -1.205% (gain/loss ratio 1.02). Best day: 2026-07-30 (15.51%); worst day: 2020-03-16 (-14.74%).
- **Volatility Characteristics:** Full-sample annualized volatility is **27.93%** (downside semi-vol 18.73%, upside semi-vol 20.78%). Historical 95% / 99% daily VaR are **-2.68%** / **-4.35%**, with 95% / 99% CVaR of **-3.89%** / **-6.05%**. Latest 20-day rolling volatility sits at the 63.3% historical percentile. Absolute return lag-1 autocorrelation (0.258) and squared return lag-1 autocorrelation (0.347) quantify volatility clustering.
- **Drawdown Behavior:** Maximum drawdown reached **-37.15%** (trough on 2022-11-03); average drawdown across all days is -7.69% (underwater mean -8.70%). The longest continuous underwater spell lasted **392** trading days, with time spent below previous peaks at **88.42%**.
- **Risk-Adjusted Performance:** Sharpe ratio **0.83**, Sortino ratio **1.23**, Calmar ratio **0.65**, return-to-max-drawdown **20.73**.
- **Benchmark-Relative Performance (vs. SPY):** Beta **1.17** (downside beta 1.11, upside beta 1.19), annualized Jensen's alpha **8.19%**, tracking error **18.48%**, information ratio **0.56**, daily return correlation **0.757** (downside 0.681, upside 0.637).
- **Return Distribution & Diagnostics:** Skewness **0.304**, excess kurtosis **8.84** (IQR 1.716%). Jarque-Bera p-value = 0.0000 (rejects Gaussian normality due to fat tails), ADF p-value = 0.0000 (rejects unit root, indicating return stationarity), Ljung-Box (lag 10) p-value = 0.0000.
- **OHLCV & Volume Behavior (Raw OHLCV):** Mean daily volume 27.63M shares, mean intraday high-low range 1.97%, Pearson correlation between $|r|$ and volume = 0.612 (descriptive association only, not causal).
- **Deepest Observed Stress Periods (Peak-to-Trough):**
  - 2021-11-19 to 2022-11-03 (end 2023-06-15): max drawdown -37.15%, 240 trading days peak-to-trough, recovered in 153d.
  - 2025-10-28 to 2026-06-25 (end 2026-10-12): max drawdown -34.50%, 164 trading days peak-to-trough, recovered in 75d.
  - 2020-02-10 to 2020-03-16 (end 2020-06-08): max drawdown -28.04%, 24 trading days peak-to-trough, recovered in 58d.

### SPY

- **Return Behavior:** Cumulative total return of **289.60%** across 2513 trading days (CAGR **14.62%**, annualized arithmetic mean 15.30%, geometric daily mean 0.0542%). Positive trading days occurred 55.10% of the time, with average gain 0.729% vs. average loss -0.763% (gain/loss ratio 0.96). Best day: 2025-04-09 (10.50%); worst day: 2020-03-16 (-10.94%).
- **Volatility Characteristics:** Full-sample annualized volatility is **18.16%** (downside semi-vol 12.89%, upside semi-vol 12.83%). Historical 95% / 99% daily VaR are **-1.70%** / **-3.32%**, with 95% / 99% CVaR of **-2.78%** / **-4.80%**. Latest 20-day rolling volatility sits at the 96.6% historical percentile. Absolute return lag-1 autocorrelation (0.355) and squared return lag-1 autocorrelation (0.419) quantify volatility clustering.
- **Drawdown Behavior:** Maximum drawdown reached **-33.72%** (trough on 2020-03-23); average drawdown across all days is -4.35% (underwater mean -5.15%). The longest continuous underwater spell lasted **488** trading days, with time spent below previous peaks at **84.55%**.
- **Risk-Adjusted Performance:** Sharpe ratio **0.70**, Sortino ratio **0.99**, Calmar ratio **0.43**, return-to-max-drawdown **8.59**.
- **Benchmark-Relative Performance (vs. SPY):** Beta **1.00** (downside beta 1.00, upside beta 1.00), annualized Jensen's alpha **0.00%**, tracking error **0.00%**, information ratio **N/A**, daily return correlation **1.000** (downside 1.000, upside 1.000).
- **Return Distribution & Diagnostics:** Skewness **-0.304**, excess kurtosis **14.35** (IQR 0.971%). Jarque-Bera p-value = 0.0000 (rejects Gaussian normality due to fat tails), ADF p-value = 0.0000 (rejects unit root, indicating return stationarity), Ljung-Box (lag 10) p-value = 0.0000.
- **OHLCV & Volume Behavior (Raw OHLCV):** Mean daily volume 78.08M shares, mean intraday high-low range 1.14%, Pearson correlation between $|r|$ and volume = 0.613 (descriptive association only, not causal).
- **Deepest Observed Stress Periods (Peak-to-Trough):**
  - 2020-02-19 to 2020-03-23 (end 2020-08-10): max drawdown -33.72%, 23 trading days peak-to-trough, recovered in 97d.
  - 2022-01-03 to 2022-10-12 (end 2023-12-13): max drawdown -24.50%, 195 trading days peak-to-trough, recovered in 294d.
  - 2018-09-20 to 2018-12-24 (end 2019-04-12): max drawdown -19.35%, 65 trading days peak-to-trough, recovered in 75d.

## 3. Comparative Cross-Asset Analysis

- **Highest historical return:** **AAPL** led on both cumulative total return (1282.75%) and CAGR (30.15%).
- **Highest volatility:** **AAPL** exhibited the highest full-sample annualized volatility (29.19%).
- **Deepest drawdown:** **AAPL** suffered the steepest peak-to-trough decline (-38.52%).
- **Strongest risk-adjusted performance:** **AAPL** achieved the highest Sharpe ratio (0.96) and **AAPL** achieved the highest Sortino ratio (1.42).
- **AAPL & MSFT vs. SPY:** `AAPL` recorded beta 1.18 and Jensen's alpha 12.96% (tracking error 20.01%); `MSFT` recorded beta 1.17 and Jensen's alpha 8.19% (tracking error 18.48%).
- **Stability of Correlations & Benchmark Relationships:** Rolling 60-day and 120-day correlations varied meaningfully over time rather than remaining static (see `correlation_matrix.csv` and `charts/rolling_correlation.png`).
- **Comparison Limitations:** Sample covers one US equity sample window, exhibits survivorship/selection bias (mega-cap winners), uses 3 overlapping mega-cap/index instruments, and depends on `yfinance` adjusted-close precision.

### Daily Return Correlations (Pearson vs. Spearman)

Pearson:
```text
        AAPL    MSFT     SPY
AAPL  1.0000  0.6332  0.7370
MSFT  0.6332  1.0000  0.7574
SPY   0.7370  0.7574  1.0000
```

Spearman:
```text
        AAPL    MSFT     SPY
AAPL  1.0000  0.5896  0.6620
MSFT  0.5896  1.0000  0.7134
SPY   0.6620  0.7134  1.0000
```

### Rolling Correlation Stability Summary

| Pair | Window | Obs | Mean | Std | Min | Max | IQR |
|---|---:|---:|---:|---:|---:|---:|---:|
| AAPL-MSFT | 20d | 2493 | 0.549 | 0.291 | -0.538 | 0.971 | 0.373 |
| AAPL-MSFT | 60d | 2453 | 0.552 | 0.237 | -0.127 | 0.952 | 0.288 |
| AAPL-MSFT | 120d | 2393 | 0.580 | 0.210 | 0.051 | 0.932 | 0.223 |
| AAPL-SPY | 20d | 2493 | 0.643 | 0.231 | -0.402 | 0.976 | 0.299 |
| AAPL-SPY | 60d | 2453 | 0.654 | 0.187 | -0.049 | 0.955 | 0.262 |
| AAPL-SPY | 120d | 2393 | 0.680 | 0.162 | 0.075 | 0.939 | 0.237 |
| MSFT-SPY | 20d | 2493 | 0.698 | 0.208 | -0.351 | 0.977 | 0.251 |
| MSFT-SPY | 60d | 2453 | 0.708 | 0.158 | 0.069 | 0.951 | 0.216 |
| MSFT-SPY | 120d | 2393 | 0.724 | 0.147 | 0.306 | 0.941 | 0.196 |

## 4. Calendar & Seasonal Descriptives

Calendar groupings below are strictly **descriptive** historical averages with observation counts; differences across weekdays or calendar months do **not** constitute proof of exploitable statistical seasonality (multiple-testing and sample-size limits apply).

| Ticker | Highest Mean Weekday (n) | Lowest Mean Weekday (n) | Highest Mean Month (n) | Lowest Mean Month (n) |
|---|---|---|---|---|
| AAPL | Wednesday 0.240% (515) | Thursday -0.047% (506) | July 7.02% (10) | September -2.10% (10) |
| MSFT | Wednesday 0.169% (515) | Tuesday 0.035% (518) | July 5.41% (10) | September -1.92% (10) |
| SPY | Monday 0.107% (469) | Thursday -0.009% (506) | November 3.64% (10) | September -1.25% (10) |

## 5. Statistical Test Methodology & Null Hypotheses

- **Jarque-Bera (`jarque_bera`):** $H_0$: skewness = 0 and excess kurtosis = 0 (Gaussian normality). Limitation: with large $N$, even modest heavy tails yield $p < 0.05$; statistical rejection does not imply any specific parametric tail model.
- **Augmented Dickey-Fuller (`augmented_dickey_fuller`):** $H_0$: unit root present (non-stationary). Rejecting $H_0$ supports mean-stationarity of daily returns but does **not** imply constant variance (volatility clustering violates strict i.i.d. stationarity).
- **Ljung-Box (`ljung_box`):** $H_0$: zero linear autocorrelation up to lag $k \in \{5, 10, 20\}$. Statistical significance at large $N$ does **not** imply economic significance after transaction costs.

## 6. Sensitivity & Robustness Checks

| Dimension | Ticker / Pair | Variant A | Value A | Variant B | Value B | Difference |
|---|---|---|---:|---|---:|---:|
| volatility_window | AAPL | 20d_mean_ann_vol | 0.2642 | 60d_mean_ann_vol | 0.2744 | -0.0103 |
| var_confidence | AAPL | var_95 | -0.0276 | var_99 | -0.0484 | -0.0208 |
| price_basis_cum_return | AAPL | adj_close_total_return | 12.8275 | raw_close_price_return | 11.7039 | 1.1236 |
| price_basis_cagr | AAPL | adj_close_cagr | 0.3015 | raw_close_cagr | 0.2905 | 0.0110 |
| price_basis_ann_vol | AAPL | adj_close_ann_vol | 0.2919 | raw_close_ann_vol | 0.2920 | -0.0001 |
| sample_period_sharpe | AAPL | full_sample_sharpe | 0.9622 | recent_5y_sharpe | 0.5812 | -0.3810 |
| volatility_window | MSFT | 20d_mean_ann_vol | 0.2513 | 60d_mean_ann_vol | 0.2599 | -0.0085 |
| var_confidence | MSFT | var_95 | -0.0268 | var_99 | -0.0435 | -0.0167 |
| price_basis_cum_return | MSFT | adj_close_total_return | 7.7001 | raw_close_price_return | 6.7626 | 0.9375 |
| price_basis_cagr | MSFT | adj_close_cagr | 0.2424 | raw_close_cagr | 0.2282 | 0.0141 |
| price_basis_ann_vol | MSFT | adj_close_ann_vol | 0.2793 | raw_close_ann_vol | 0.2795 | -0.0001 |
| sample_period_sharpe | MSFT | full_sample_sharpe | 0.8259 | recent_5y_sharpe | 0.2766 | -0.5492 |
| volatility_window | SPY | 20d_mean_ann_vol | 0.1509 | 60d_mean_ann_vol | 0.1581 | -0.0072 |
| var_confidence | SPY | var_95 | -0.0170 | var_99 | -0.0332 | -0.0162 |
| price_basis_cum_return | SPY | adj_close_total_return | 2.8960 | raw_close_price_return | 2.3272 | 0.5688 |
| price_basis_cagr | SPY | adj_close_cagr | 0.1462 | raw_close_cagr | 0.1282 | 0.0180 |
| price_basis_ann_vol | SPY | adj_close_ann_vol | 0.1816 | raw_close_ann_vol | 0.1822 | -0.0006 |
| sample_period_sharpe | SPY | full_sample_sharpe | 0.7031 | recent_5y_sharpe | 0.4757 | -0.2274 |
| rolling_corr_window_std | AAPL-MSFT | 20d_corr_std | 0.2910 | 120d_corr_std | 0.2102 | 0.0808 |
| rolling_corr_window_std | AAPL-SPY | 20d_corr_std | 0.2313 | 120d_corr_std | 0.1615 | 0.0698 |
| rolling_corr_window_std | MSFT-SPY | 20d_corr_std | 0.2075 | 120d_corr_std | 0.1468 | 0.0607 |

**Sensitivity Takeaways:**
- Relative annualized volatility ordering (AAPL > MSFT > SPY) is stable across 20-day vs. 60-day rolling averages and across `adj_close` vs. raw `close` returns, though shorter 20-day windows exhibit sharper volatility spikes.
- Using unadjusted `close` instead of `adj_close` materially understates multi-year cumulative return and CAGR (especially for dividend-paying instruments), confirming that mixing price-only and total-return series would distort cross-asset comparisons.
- Moving from the full sample to a recent 5-year sub-period shifts Sharpe ratios due to changing market volatility regimes and prevailing Treasury yields.
