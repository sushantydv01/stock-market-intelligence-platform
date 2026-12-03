# Milestone 4 — ML Forecasting, Anomaly & Regime Evaluation Summary

- **Generated At (UTC):** 2026-12-03T15:45:24.222760+00:00
- **Primary Target:** Five-trading-session forward adjusted-close return ($P_{t+5}/P_t - 1$)
- **Hardware Profile:** CPU-only lightweight scikit-learn execution (8 GB RAM safe)

> **Honesty & Non-Advisory Note:** Five-day equity return forecasting has low signal-to-noise ratio. Negative out-of-sample $R^2$ values are reported explicitly whenever models fail to outperform simple baselines.

## 1. Held-Out Test Set Performance vs. Baselines

| Ticker | Model | RMSE (%) | MAE (%) | OOS R^2 | Dir. Acc | Beats Zero RMSE | Beats Mean RMSE |
|---|---|---:|---:|---:|---:|---|---|
| AAPL | zero_return_baseline | 4.163% | 3.116% | -0.0143 | 56.18% | False | False |
| AAPL | historical_mean_baseline | 4.135% | 3.075% | -0.0009 | 56.18% | True | False |
| AAPL | ridge_regression | 4.275% | 3.165% | -0.0699 | 52.79% | False | False |
| AAPL | random_forest | 4.128% | 3.064% | 0.0025 | 56.18% | True | True |
| MSFT | zero_return_baseline | 4.420% | 3.026% | -0.0027 | 53.78% | False | True |
| MSFT | historical_mean_baseline | 4.426% | 3.040% | -0.0055 | 53.78% | False | False |
| MSFT | ridge_regression | 4.530% | 3.211% | -0.0532 | 49.60% | False | False |
| MSFT | random_forest | 4.446% | 3.066% | -0.0147 | 54.78% | False | False |
| SPY | zero_return_baseline | 2.151% | 1.572% | -0.0133 | 56.97% | False | False |
| SPY | historical_mean_baseline | 2.138% | 1.546% | -0.0008 | 56.97% | True | False |
| SPY | ridge_regression | 2.126% | 1.566% | 0.0100 | 51.59% | True | True |
| SPY | random_forest | 2.159% | 1.555% | -0.0209 | 55.38% | False | False |

## 2. Top Features by Held-Out Random Forest Permutation Importance

- **AAPL:** `dist_from_high_60d` (0.00023), `drawdown_from_peak_252d` (0.00014), `ret_60d` (0.00010)
- **MSFT:** `dist_from_high_60d` (0.00010), `vol_60d` (0.00005), `volume_volatility_20d` (0.00005)
- **SPY:** `ret_60d` (0.00012), `momentum_60d` (0.00011), `dist_from_high_60d` (0.00008)
- *Note:* Feature importance reflects model sensitivity only, not causal drivers, and held-out permutation importances near/below zero indicate noisy predictors.

## 3. Anomaly Detection Summary

```text
anomaly_type  price_range_outlier  return_outlier  volatility_spike  volume_spike
ticker                                                                           
AAPL                          105              70               153           118
MSFT                           94              59               142           121
SPY                           122              75               143            88
```

## 4. Volatility Regime Summary

| Ticker | Regime | Days | Share | Ann. Return (Approx) | Realized Ann. Vol | Avg Spell (d) | Self-Trans Prob |
|---|---|---:|---:|---:|---:|---:|---:|
| AAPL | Low Volatility | 827 | 33.2% | 26.20% | 16.62% | 17.2 | 0.943 |
| AAPL | Normal Volatility | 829 | 33.3% | 38.31% | 24.60% | 10.2 | 0.902 |
| AAPL | High Volatility | 837 | 33.6% | 26.15% | 41.02% | 22.0 | 0.955 |
| MSFT | Low Volatility | 782 | 31.4% | 40.26% | 14.78% | 15.6 | 0.936 |
| MSFT | Normal Volatility | 863 | 34.6% | 16.89% | 23.10% | 9.9 | 0.900 |
| MSFT | High Volatility | 848 | 34.0% | 20.35% | 39.53% | 21.7 | 0.954 |
| SPY | Low Volatility | 761 | 30.5% | 20.11% | 7.76% | 16.9 | 0.941 |
| SPY | Normal Volatility | 957 | 38.4% | 9.61% | 13.07% | 13.1 | 0.924 |
| SPY | High Volatility | 775 | 31.1% | 17.16% | 28.25% | 25.8 | 0.963 |
