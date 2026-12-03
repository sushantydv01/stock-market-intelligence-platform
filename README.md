# Stock Market Analysis Platform

A modular full-stack quantitative market analysis, econometric risk, traditional ML research, and hypothetical portfolio analytics platform built in Python, DuckDB, FastAPI, TypeScript, and Next.js.

It upgrades a legacy notebook and Tableau coursework project into a reproducible data pipeline, quantitative analytics engine, versioned REST API, and interactive web workspace backed strictly by verifiable historical market and US Treasury yield data.

---

## Core Capabilities

| Layer | Implementation Status | Key Capabilities |
|---|---|---|
| **1. Data Engineering** | Implemented | Sequential `yfinance` ingestion (`auto_adjust=False`, `actions=True`), schema/OHLC quarantine validation, 3-layer Snappy Parquet storage, and read-only DuckDB views (`AAPL`, `MSFT`, `SPY`: `2016-12-05` to `2026-12-03`, `2,513` bars/ticker, `121` corporate actions). |
| **2. Quantitative Analytics & EDA** | Implemented | Adjusted-close cumulative & annualized CAGR/arithmetic returns, multi-horizon rolling returns, drawdown curves & recovery episodes, 90%/95%/99% historical VaR/CVaR, Sharpe/Sortino/Calmar/Treynor aligned backward with official FRED `DGS3MO`, CAPM benchmark comparison (`SPY`), Pearson/Spearman return correlations. |
| **3. ML Research & Diagnostics** | Implemented | 43 strictly causal features, 5-trading-session forward return target, purged chronological walk-forward `Ridge` & `RandomForestRegressor` vs. `ZeroReturnBaseline` / `HistoricalMeanBaseline`, causal 60d robust MAD anomaly detection (`1,290` flagged events), and dev-calibrated 20d volatility tertile regimes. |
| **4. Portfolio Analytics** | Implemented | Long-only custom weights (strict `100.00%` check without silent normalization), unit-based Buy & Hold plus Monthly/Quarterly/Annual rebalancing over Adjusted Close, weight drift, exact dollar & return attribution reconciliation, FRED `DGS3MO` risk, and aligned multi-portfolio comparison. |
| **5. FastAPI Backend (`apps/api/`)** | Implemented | Versioned `/api/v1` REST endpoints with Pydantic v2 contracts, bounded `TTLCache`, thread-safe read-only DuckDB access, strict CORS rules, and sanitized HTTP error responses. |
| **6. Next.js Frontend (`apps/web/`)** | Implemented | 12 App Router pages (Market Overview, Market Data, Performance, Risk, Correlation, Forecast Research, Anomalies, Volatility Regimes, Portfolio Builder, Portfolio Overview, Portfolio Risk, Portfolio Comparison) with custom responsive SVG charts and tabular financial typography. |
| **Future Planned Scope** | Planned | External financial news feeds and grounded research assistant layers (not part of this release). |

---

## Architecture & Storage Layout

```text
Stock_Market_Analysis/
├── src/market_intelligence/      # Core Python quantitative, storage, ML & portfolio packages
│   ├── ingestion/                # yfinance extraction + FRED DGS3MO yields
│   ├── validation/               # Data quality checks & quarantine reporting
│   ├── storage/                  # 3-layer Parquet store + DuckDB analytical views
│   ├── analytics/                # Returns, risk, VaR/CVaR, drawdowns, CAPM, correlation
│   ├── features/                 # 43 causal price/volatility/volume/technical/benchmark features
│   ├── models/                   # Purged walk-forward forecasters, MAD anomalies & volatility regimes
│   ├── portfolio/                # Long-only portfolio validation, rebalancing, attribution & risk
│   └── research/                 # Reproducible EDA & ML evaluation report generators
├── apps/
│   ├── api/                      # FastAPI v1 backend (schemas, services, routers, read-only DuckDB)
│   └── web/                      # Next.js 16 + TypeScript + Tailwind v4 dashboard (12 routes)
├── scripts/                      # CLI pipelines for ingestion, EDA research, and ML evaluation
├── tests/                        # Unit, financial verification, validation, API & integration suites
├── docs/                         # Architecture, API, frontend, pipeline, portfolio methodology & screenshots
└── legacy/                       # Archived coursework notebooks, READMEs, screenshots & Tableau workbooks
```

---

## Technology Stack

- **Data & Quantitative Core:** Python 3.12, DuckDB, PyArrow / Parquet, Pandas, NumPy, SciPy, Statsmodels, Scikit-Learn, yfinance
- **Backend API:** FastAPI, Uvicorn (single-worker local config), Pydantic v2, `pytest`, `ruff`
- **Frontend Dashboard:** Next.js 16 (App Router), React 19, TypeScript (strict), Tailwind CSS v4, custom SVG financial charts, Lucide icons, ESLint, Vitest

---

## Installation & Configuration

Run all commands from the inner repository root (`Stock_Market_Analysis/`):

### 1. Python Environment
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
```

### 2. Frontend Dependencies & API URL
```bash
cd apps/web
npm install
cp .env.example .env.local
```

Default configuration values (`.env.example` & `apps/web/.env.example`):
- Backend CORS origins: `API_CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000`
- Backend cache TTL: `API_CACHE_TTL_SECONDS=60`
- Frontend API base URL: `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1`

---

## Running the Pipelines & Application

### Data, EDA & Model Evaluation Pipelines
```bash
# 1. Ingest historical prices & corporate actions
.venv/bin/python scripts/ingest_market_data.py --tickers AAPL MSFT SPY --mode full --period 10y

# 2. Refresh FRED DGS3MO yields & generate Milestone 3 EDA reports
.venv/bin/python scripts/run_eda_research.py --refresh-rf

# 3. Generate causal features, purged walk-forward evaluations, anomalies & regimes
.venv/bin/python scripts/run_model_evaluation.py
```

See [docs/pipeline/README.md](docs/pipeline/README.md) for incremental refresh flags and data integrity guarantees.

### Starting the Web Application
Start FastAPI (Terminal 1) and Next.js (Terminal 2):

```bash
# Terminal 1: FastAPI backend (single worker)
.venv/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --workers 1

# Terminal 2: Next.js frontend
cd apps/web && npm run dev
```

- Web UI: `http://127.0.0.1:3000`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`

---

## Testing & Verification Commands

```bash
# Backend lint, format check & Python test suite with coverage
.venv/bin/ruff check src tests scripts apps
.venv/bin/ruff format --check src tests scripts apps
.venv/bin/pytest --cov=market_intelligence --cov=apps.api --cov-report=term-missing -v

# Frontend strict TypeScript, ESLint, Vitest & production build
cd apps/web && npm run typecheck && npm run lint && npm test && npm run build
```

---

## Dashboard Screenshots

| Market Overview | Performance & Drawdowns |
|---|---|
| ![Market Overview](docs/screenshots/01_overview.png) | ![Performance Analytics](docs/screenshots/03_performance.png) |

| Correlation Matrices | Forecast Research (Honest Unavailable Status) |
|---|---|
| ![Correlation Analysis](docs/screenshots/05_correlation.png) | ![Forecast Research](docs/screenshots/06_forecast_research.png) |

| Portfolio Builder | Portfolio Performance & Drift |
|---|---|
| ![Portfolio Builder](docs/screenshots/09_portfolio_builder.png) | ![Portfolio Overview](docs/screenshots/10_portfolio_overview.png) |

| Portfolio Risk & Benchmark | Portfolio Comparison |
|---|---|
| ![Portfolio Risk](docs/screenshots/11_portfolio_risk.png) | ![Portfolio Comparison](docs/screenshots/12_portfolio_comparison.png) |

---

## Documentation Index

- **System Architecture & Git Policy:** [docs/architecture/README.md](docs/architecture/README.md)
- **Data Pipeline & Reproducibility:** [docs/pipeline/README.md](docs/pipeline/README.md)
- **FastAPI `/api/v1` Endpoint Reference:** [docs/api/README.md](docs/api/README.md)
- **Next.js Frontend Architecture:** [docs/frontend/README.md](docs/frontend/README.md)
- **Portfolio Simulation & Attribution Methodology:** [docs/portfolio/methodology.md](docs/portfolio/methodology.md)
- **Release Readiness Checklist:** [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md)

---

## Key Methodological Disclosures & Known Limitations

1. **Non-Advisory Research Scope:** All market metrics, portfolio backtests, anomaly flags, volatility regimes, and baseline forecasts are strictly for quantitative research and educational demonstration. Nothing constitutes investment advice or executable trade signals.
2. **Forecasting Limitation & Honest Unavailability:** Evaluated five-trading-day equity return models exhibit near-zero or negative out-of-sample $R^2$ (`reports/model_evaluation/forecast_metrics.csv`). No serialized live inference model is deployed in `models/`; `/api/v1/forecasting/{ticker}/latest` and `/forecasting` accurately report `status="unavailable"` and never train models or fabricate forecasts during requests.
3. **Portfolio Simulation Assumptions:** Historical simulations use Adjusted Close (`adj_close`) as a split- and dividend-reinvested total-return proxy and exclude brokerage commissions, bid-ask spreads, slippage, taxes, margin borrowing, and external cash deposits/withdrawals.
4. **Data Source Dependencies:** Daily market prices come from `yfinance`; US Treasury constant-maturity rates use public `FRED DGS3MO` CSV feeds (subject to a 1–2 business day publication lag, aligned backward causally without future lookahead).
5. **Client Session Persistence:** Portfolio draft configurations persist per browser session via `sessionStorage` without authentication or a separate user database.
