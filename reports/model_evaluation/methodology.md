# Milestone 4 — Feature Engineering, Forecasting, Anomaly & Regime Methodology

- **Run Timestamp (UTC):** 2026-12-03T15:45:24.222760+00:00
- **Instruments Evaluated:** AAPL, MSFT, SPY
- **Causal Features Engineered:** 43 features

> **Research Disclaimer:** All forecasting, anomaly, and regime outputs are strictly for quantitative research and model evaluation. Nothing in this document guarantees profitable trading or constitutes buy/sell advice.

## 1. Forecast Target Definition

- **Target:** Five-trading-session forward adjusted-close return:
  $$Y_t = \frac{P_{t+5}}{P_t} - 1$$
- Computed strictly per ticker after chronological sorting so target windows never cross ticker boundaries. Trailing 5 trading sessions without a complete future horizon are excluded from supervised splits.

## 2. Leakage-Safe Chronological Evaluation

- **Development Walk-Forward Folds:** 4 expanding-window chronological folds across the initial ~80% development period.
- **Untouched Held-Out Test Set:** Final ~20% of supervised observations, kept untouched during hyperparameter selection (`Ridge` `alpha` and `RandomForest` `max_depth`).
- **Purge / Embargo Gap:** **5 trading sessions** between every training end and validation/test start so overlapping 5-session forward labels cannot leak.
- **Train-Only Preprocessing:** Median `SimpleImputer` and `StandardScaler` are fit exclusively on each training fold.

## 3. Models & Baselines

1. **Zero-Return Baseline:** Predicts `0.0`.
2. **Historical Mean Baseline:** Predicts the training-fold mean 5-day return.
3. **Ridge Regression:** L2-regularized linear model with train-only scaling.
4. **Random Forest Regressor:** Shallow depth-constrained ensemble (`min_samples_leaf=20`, `n_jobs=1`) sized conservatively for 8 GB unified memory.

## 4. Anomaly & Regime Methodology

- **Anomaly Detection:** Strictly causal 60-day trailing robust MAD z-scores (`shift(1)` baseline, threshold `|z| >= 3.5`) across daily return outliers, 20d volatility jumps, volume spikes, and intraday price-range outliers.
- **Market Regimes:** Transparent 20-day rolling volatility tertile classification (`Low Volatility`, `Normal Volatility`, `High Volatility`) using 33rd/67th percentile thresholds calibrated exclusively on the chronological development window.
