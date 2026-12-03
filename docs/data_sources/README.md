# Data Sources & Storage Details

> **Status (Milestone 3 Audited):** Market data (`yfinance`), official FRED US Treasury yields (`DGS3MO`), and Parquet/DuckDB persistence are **implemented**. Financial news and Gemini research assistant remain **planned**.

## Primary Market Data Source: `yfinance`

- **Client:** `YFinanceClient` (`yfinance==1.8.0` via `yf.download(..., interval="1d", auto_adjust=False, actions=True, threads=False, progress=False)`).
- **Initial Assets:** `AAPL`, `MSFT`, `SPY` (watchlist expandable via CLI `--tickers` or pipeline arguments).
- **Target Horizon:** ~10 years (`period="10y"`), capturing actual source history without fabricating missing dates (`2016-12-05` to `2026-12-03`, `2,513` trading days per ticker).

## Primary Risk-Free Rate Source: Official FRED `DGS3MO`

- **Series:** `DGS3MO` — Market Yield on U.S. Treasury Securities at 3-Month Constant Maturity, Quoted on an Investment Basis (`percent_per_annum`), retrieved directly from the public FRED CSV endpoint (`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO`, no API key required).
- **Fallback Policy:** Only if FRED is unreachable and fallback is explicitly permitted does ingestion fall back to Yahoo Finance `^IRX`, explicitly tagged `source="yfinance_fallback"`. Missing observations (bank holidays encoded as blank or `.` in FRED) are dropped—never silently zeroed or backfilled from future dates.
- **Storage & Schema (`data/reference/risk_free_rates.parquet` & DuckDB `reference_risk_free_rates`):** `date`, `observation_date`, `series_id`, `yield_pct`, `annualized_rate`, `daily_rf_rate`, `units`, `yield_convention`, `source`, `retrieved_at`.
- **Annual-to-Daily Conversion:** `daily_rf_rate = (1 + yield_pct / 100)**(1 / 252) - 1`, aligned strictly backward-only (`merge_asof(..., direction="backward")`) so each trading date receives only the latest prior or same-day Treasury observation.

## Corporate Actions Representation in `yfinance`

- In `yfinance` daily history with `actions=True`, non-event trading days carry `0.0` in `Dividends` and `Stock Splits`.
- During extraction (`extract_corporate_actions`), only dates where `dividends > 0` or `stock_splits > 0` are persisted as corporate-action event rows, keeping missing components as `NaN`/`NULL` rather than `0.0`.
- **Legacy Reference Datasets (Unchanged):** `data/raw/raw_stock_data.csv` and `data/curated/cleaned_stock_data.csv` remain preserved unmodified from Cohort-2.
