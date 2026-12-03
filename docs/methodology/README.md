# Quantitative & ML Methodology

> **Status (Milestone 4):** Quantitative return/risk/benchmark analytics (Milestone 3) and causal feature engineering, 5-trading-session return forecasting, anomaly detection, and volatility regime analysis (Milestone 4) are **implemented**.

## Implemented Quantitative Conventions (Milestone 3)

- **Return Basis:** Adjusted closing prices (`adj_close`) for multi-horizon simple returns, log returns, cumulative compounding, CAGR (`(P_end / P_start)**(252 / N_returns) - 1`), and arithmetic vs. geometric means. Raw OHLCV fields are used strictly for intraday range, open-to-close, overnight gap, and volume behavior, never mixed with adjusted total-return metrics.
- **Dynamic Risk-Free Rate:** Official FRED `DGS3MO` (3-Month US Treasury Constant Maturity yield, `percent_per_annum`) converted to daily compounded rate `(1 + yield_pct / 100)**(1 / 252) - 1` and aligned strictly backward-only (`merge_asof(..., direction="backward")`) with zero future look-ahead. Never silently substitutes zero.
- **Risk & Drawdown Conventions:** Annualized volatility (`std(ddof=1) * sqrt(252)`), downside/upside semi-deviation around `MAR = 0`, historical VaR & CVaR at 90%/95%/99% (negative return threshold convention), and complete wealth-index drawdown time series.
- **Efficiency & Benchmark Metrics:** Sharpe, Sortino, Calmar, Treynor, Information Ratio, OLS beta, Jensen's alpha, tracking error, and upside/downside conditional beta & correlation computed strictly on date-aligned returns vs. `SPY`, with explicit zero-denominator and short-sample `NaN` guards.
- **Statistical Diagnostics:** Jarque-Bera normality, Augmented Dickey-Fuller stationarity, and Ljung-Box autocorrelation tests with documented null hypotheses and explicit separation between descriptive calendar/volume patterns and causal or economic claims.

## Implemented Feature Engineering & ML Methodology (Milestone 4)

- **Forecast Target:** Five-trading-session forward adjusted-close return $Y_t = P_{t+5}/P_t - 1$, constructed strictly per ticker without crossing ticker boundaries; incomplete trailing target horizons are excluded from supervised splits.
- **Causal Features:** 43 features across returns, rolling volatility, technical indicators (SMAs, momentum, Wilder's 14-day RSI, drawdowns), raw volume/intraday range, and `SPY` benchmark-relative series—all computed strictly using observations at `<= t`.
- **Leakage-Safe Chronological Evaluation:** 4 expanding-window walk-forward folds across the ~80% development period with a **5-trading-session purge gap** between training end and validation/test start, followed by an untouched ~20% held-out test set. Median imputation and standardization are fit exclusively on each training fold.
- **Models & Baselines:** Zero-Return Baseline, Historical Mean Baseline, Ridge Regression, and depth-constrained Random Forest Regressor (`n_jobs=1`), evaluated on MAE, RMSE, out-of-sample $R^2$, directional accuracy, and bias.
- **Anomaly & Regime Detection:** Strictly causal 60-day trailing robust MAD z-scores (`shift(1)` baseline) for return/volatility/volume/range anomalies, and training-calibrated 20-day volatility tertiles (`Low`, `Normal`, `High`) with spell duration and transition probability reporting.
