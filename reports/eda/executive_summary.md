# Milestone 3 — Quantitative Research Executive Summary

- **Generated At (UTC):** 2026-12-03T15:38:30.612114+00:00
- **Data Source:** Curated `yfinance` Parquet via DuckDB (`data/market_intelligence.duckdb`)
- **Observed Trading Span:** 2016-12-05 to 2026-12-03 (2513 trading days)
- **Return & Risk-Free Basis:** Adjusted Close (`adj_close`) total returns; Official DGS3MO (FRED, aligned mean 2.56% annualized, daily compounded `(1+r)**(1/252)-1`).

> **Disclaimer:** Descriptive historical research only. Past performance does not predict future results, and nothing in this summary constitutes investment advice or a buy/sell recommendation.

## Key Headline Findings

- **Highest Historical Compound Return (CAGR):** **AAPL** at 30.15% annualized (1282.75% cumulative).
- **Highest Annualized Volatility:** **AAPL** at 29.19% annualized.
- **Deepest Peak-to-Trough Drawdown:** **AAPL** at -38.52% (on 2019-01-03).
- **Highest Historical Risk-Adjusted Return (Sharpe Ratio):** **AAPL** at 0.96 (Sortino 1.42).

## Summary Snapshot

| Ticker | Days | Cum. Total Return | CAGR | Ann. Vol | Sharpe | Sortino | Max Drawdown | Beta (vs SPY) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AAPL | 2513 | 1282.75% | 30.15% | 29.19% | 0.96 | 1.42 | -38.52% | 1.18 |
| MSFT | 2513 | 770.01% | 24.24% | 27.93% | 0.83 | 1.23 | -37.15% | 1.17 |
| SPY | 2513 | 289.60% | 14.62% | 18.16% | 0.70 | 0.99 | -33.72% | 1.00 |
