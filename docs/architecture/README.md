# System Architecture Overview

> **Status (Milestone 8 — Audited):** All planned platform components up to Milestone 7 (data pipelines, DuckDB/Parquet storage, quantitative analytics + FRED `DGS3MO`, ML feature engineering & research evaluation, FastAPI `/api/v1` backend, Next.js 12-page dashboard, and historical portfolio analytics) are implemented and audited. External financial news and LLM assistant layers remain reserved for future milestones.

---

## End-to-End Architecture

```mermaid
flowchart LR
    YF["yfinance Daily OHLCV & Actions"] --> L1["Layer 1 Raw Parquet (data/raw/yfinance/)"]
    FRED["FRED DGS3MO CSV Yield"] --> REF["Reference Parquet (data/reference/)"]
    L1 --> VAL["Schema & OHLC Validation"]
    VAL --> L2["Layer 2 Curated + Quarantine Parquet"]
    L2 --> DDB["DuckDB Analytical Views (data/market_intelligence.duckdb)"]
    REF --> DDB
    DDB --> QUANT["Quantitative Analytics (returns, risk, benchmark, correlation)"]
    DDB --> FEAT["Causal Feature Pipeline (43 features -> data/features/)"]
    FEAT --> ML["Purged Walk-Forward ML, Anomalies & Volatility Regimes"]
    DDB --> PORT["Portfolio Engine (Buy & Hold + Periodic Rebalancing)"]
    QUANT --> PORT
    DDB --> API["FastAPI /api/v1 (Read-Only DuckDB + TTLCache)"]
    QUANT --> API
    ML --> API
    PORT --> API
    API --> WEB["Next.js App Router Frontend (12 Analytical Pages + SVG Charts)"]
```

---

## Implemented Source Modules

1. **Ingestion & Reference Data ([src/market_intelligence/ingestion/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/ingestion)):**
   - `yfinance_client.py` & `market_data_pipeline.py`: Sequential `yfinance` extraction (`auto_adjust=False`, `actions=True`), overlap incremental refresh, raw atomic Parquet persistence.
   - `risk_free_rate.py`: Official FRED `DGS3MO` retrieval (`^IRX` fallback only when FRED is unreachable, explicitly tagged).
2. **Validation & Storage ([src/market_intelligence/validation/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/validation), [storage/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/storage)):**
   - `market_data_validation.py`, `validation_report.py`: Duplicate detection, finite positive price guards, OHLC checks, and quarantine isolation.
   - `parquet_store.py`, `duckdb_store.py`: Snappy Parquet layers and `data/market_intelligence.duckdb` analytical views.
3. **Quantitative Analytics & EDA ([src/market_intelligence/analytics/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/analytics), [research/eda_pipeline.py](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/research/eda_pipeline.py)):**
   - Multi-horizon returns, drawdown series & recovery episodes, historical VaR/CVaR, Sharpe/Sortino/Calmar/Treynor, CAPM beta/alpha vs. `SPY`, return-based Pearson/Spearman correlations, statistical tests, and `reports/eda/` artifacts.
4. **Feature Engineering & ML Research ([src/market_intelligence/features/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/features), [models/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/models), [research/model_evaluation.py](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/research/model_evaluation.py)):**
   - 43 strictly causal features + separated 5-trading-session forward return targets (`data/features/market_features.parquet`).
   - Purged chronological walk-forward Ridge & Random Forest vs. Zero-Return & Historical-Mean baselines, causal 60d robust MAD anomaly detector, and dev-calibrated volatility regime classification under `reports/model_evaluation/`.
5. **Portfolio Analytics Engine ([src/market_intelligence/portfolio/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/src/market_intelligence/portfolio)):**
   - Long-only allocation validation, common calendar alignment without forward-filling, Buy & Hold + Monthly/Quarterly/Annual rebalancing over `adj_close`, exact dollar/return attribution reconciliation, FRED `DGS3MO` risk ratios, and `SPY` benchmark comparison. See [docs/portfolio/methodology.md](../portfolio/methodology.md).
6. **FastAPI REST Backend ([apps/api/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/apps/api)):**
   - Versioned `/api/v1` endpoints serving read-only DuckDB queries via lock-guarded `DuckDBMarketStore(..., read_only=True)`, bounded `TTLCache`, strict CORS rules (`GET`/`POST`/`OPTIONS`), and sanitized HTTP error payloads (`400`/`404`/`422`/`503`/`500`). See [docs/api/README.md](../api/README.md).
7. **Next.js Frontend ([apps/web/](file:///Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis/apps/web)):**
   - 12 App Router pages (8 market/analytics/ML pages + 4 portfolio pages), typed fetch client with abort/deduplication guards, and reusable responsive SVG charts. See [docs/frontend/README.md](../frontend/README.md).

---

## Generated Data & Artifact Git Policy

| Artifact Category | Current Disk Size | Recommended Git Policy | Notes |
|---|---|---|---|
| `data/raw/raw_stock_data.csv`, `data/curated/cleaned_stock_data.csv`, `legacy/` | ~3.7 MB (`legacy/`) | **Preserve / Track** | Original coursework baseline artifacts required by project migration history. |
| `data/raw/yfinance/`, `data/curated/`, `data/features/`, `data/reference/`, `data/market_intelligence.duckdb` | ~4.5 MB total | **Git-ignore in long-term growth; regenerate via scripts** | Reproducible cleanly via `scripts/ingest_market_data.py`, `run_eda_research.py`, and `run_model_evaluation.py`. |
| `reports/eda/`, `reports/model_evaluation/`, `reports/validation/` | ~6.1 MB total | **Optionally track summary Markdown/CSV or regenerate via CLI** | Generated outputs are fast to reproduce offline once market Parquet data is present. |
| `docs/screenshots/` | ~2–3 MB | **Track selectively** | Visual release documentation referenced directly in `README.md`. |
| `apps/web/.next/`, `apps/web/node_modules/`, `.venv/` | ~780 MB+ | **Strictly Git-ignored** | Already excluded cleanly in `.gitignore`. |
