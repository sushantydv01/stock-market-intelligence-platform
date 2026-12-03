# Data Pipeline & Local Reproducibility Guide

Run all commands from the inner repository root (`Stock_Market_Analysis/`).

---

## 1. Python & Environment Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
```

> **Credentials Note:** No API keys are required to run market data ingestion (`yfinance`), Treasury yield retrieval (public FRED `DGS3MO` CSV), EDA, ML evaluation, FastAPI, or Next.js. `GEMINI_API_KEY` in `.env.example` is reserved solely as an optional placeholder for future assistant milestones.

---

## 2. Historical Market Data Pipeline (Layer 1 → Layer 2 → DuckDB)

### Full 10-Year Initial Load
```bash
.venv/bin/python scripts/ingest_market_data.py --tickers AAPL MSFT SPY --mode full --period 10y
```

### Idempotent Incremental Refresh (Overlap Window)
```bash
.venv/bin/python scripts/ingest_market_data.py --tickers AAPL MSFT SPY --mode incremental --overlap-days 7
```

What this guarantees cleanly:
1. Raw extraction uses `yfinance` (`auto_adjust=False`, `actions=True`) written atomically per ticker under `data/raw/yfinance/`.
2. Validation (`market_data_validation.py`) quarantines invalid OHLC/numeric rows into `data/curated/quarantine/` and writes clean deduplicated Parquet to `data/curated/market_prices/market_prices.parquet` and `data/curated/corporate_actions/corporate_actions.parquet`.
3. Partial ticker failures are isolated so failed tickers never corrupt already validated instruments.
4. `DuckDBMarketStore.register_views()` registers read-only analytical views (`curated_market_prices`, `curated_corporate_actions`, `quarantined_market_prices`, `data_availability`, `reference_risk_free_rates`, `market_features`) in `data/market_intelligence.duckdb`.

---

## 3. Quantitative Research & Reference Yield Pipeline

```bash
.venv/bin/python scripts/run_eda_research.py --refresh-rf
```

- Downloads/refreshes official US Treasury 3-month constant-maturity yields (`FRED DGS3MO`, falling back to `^IRX` only when FRED is unreachable, tagged explicitly).
- Stores reference rates under `data/reference/risk_free_rates.parquet`.
- Outputs CSV tables, Markdown summaries, and 12 charts under `reports/eda/`.

---

## 4. Feature Engineering & ML Research Pipeline

```bash
.venv/bin/python scripts/run_model_evaluation.py
```

- Builds 43 strictly causal features plus separated 5-trading-session forward return targets under `data/features/market_features.parquet`.
- Evaluates `ZeroReturnBaseline`, `HistoricalMeanBaseline`, `Ridge`, and `RandomForestRegressor` across purged walk-forward splits (5-session purge gap + untouched final test window).
- Runs 60-day trailing MAD anomaly detection and development-calibrated 20-day volatility regime classification under `reports/model_evaluation/`.

---

## 5. Starting Backend & Frontend Servers Locally

### Terminal 1 — FastAPI Backend (Single Uvicorn Worker)
```bash
.venv/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --workers 1
```
*(If port `8000` is occupied on your host, select another port such as `8012` and update `NEXT_PUBLIC_API_BASE_URL` accordingly.)*

### Terminal 2 — Next.js Frontend
```bash
cd apps/web
npm install
cp .env.example .env.local
npm run dev
```

Open `http://127.0.0.1:3000` (or `http://localhost:3000`) and inspect API OpenAPI docs at `http://127.0.0.1:8000/docs`.
