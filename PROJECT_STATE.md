# PROJECT_STATE.md

**Last Updated:** 2026-12-03 (Milestone 8 Final QA, Optimization & Release Readiness Complete)

---

## 1. Project Objective

Upgrade the legacy Cohort-2 Stock Market Analysis coursework into an **AI-Powered Stock Market Intelligence Platform** supporting reproducible market data engineering, quantitative analytics, explainable ML forecasting, anomaly and regime detection, hypothetical portfolio analytics, free-source financial news intelligence, a Gemini-powered grounded research assistant, and a FastAPI + Next.js web application.

## 2. Approved Architecture Decisions

- **Initial Assets:** `AAPL`, `MSFT`, `SPY` (expandable watchlist)
- **Historical Data Target:** ~10 years of daily data (`yfinance` initially)
- **Storage:** 3-layer Parquet + local DuckDB (`data/market_intelligence.duckdb`)
- **Backend / Frontend:** Python + FastAPI (`apps/api/`, Milestone 5) and Next.js + TypeScript (`apps/web/`, Milestone 6)
- **ML Stack:** `scikit-learn`, `statsmodels`, `scipy`, `matplotlib` (8 GB M3 RAM safe)
- **AI Provider:** Gemini API (configured locally in a later milestone)
- **Forecasting Target:** Five-trading-session forward adjusted-close return ($P_{t+5}/P_t - 1$)
- **Risk-Free Rate:** Official FRED `DGS3MO` 3-Month Constant Maturity Treasury yield (`merge_asof` backward-aligned)
- **Legacy Tableau:** Retired and archived under `legacy/`
- **Git & Root Policy:** Inner Git repository preserved as project root; original Git history preserved

## 3. Repository Root

- **Outer workspace directory:** `/Users/sushantydv01/Desktop/Stock_Market_Analysis`
- **Actual Git repository root:** `/Users/sushantydv01/Desktop/Stock_Market_Analysis/Stock_Market_Analysis`

## 4. Current Branch and Starting Commit

- **Branch:** `main`
- **Remote:** `origin` (`https://github.com/sushantydv01/Stock_Market_Analysis.git`)
- **Starting Commit:** `cb080bb644370bf702c51e49d8599b6d074d5ba9` (`first commit`)

## 5. Completed Milestones

- **Phase 0 — Comprehensive Read-Only Repository Audit:** Complete.
- **Milestone 1 — Repository Normalisation & Engineering Foundation:** Verified and Complete.
- **Milestone 2 — Data Engineering Pipeline:** Complete.
- **Milestone 3 — Quantitative Analytics Engine & Research EDA:** Audited and Complete (upgraded risk-free rate to official FRED `DGS3MO`; no silent zero substitution).
- **Milestone 4 — Feature Engineering, 5-Day Return Forecasting, Anomaly & Regime Analysis:** Complete.
- **Milestone 5 — FastAPI Backend:** Complete.
- **Milestone 6 — Professional Financial Analytics Frontend (`apps/web/`):** Complete.
- **Milestone 7 — Portfolio Analytics & Dashboard Integration:** Complete.
- **Milestone 8 — Final Quality Assurance, Optimization & Release Readiness:** Complete.

## 6. Current Milestone

- **Milestone 8:** Complete (**READY FOR PORTFOLIO RELEASE**, awaiting user review).

## 7. Implemented Components

- **Milestone 1 Foundations:** `pyproject.toml`, `.gitignore`, `.env.example`, `.venv/` (Python 3.12.16), `src/market_intelligence/` tree, `legacy/` archival, preserved CSVs.
- **Milestone 2 Data Pipeline:** `yfinance_client.py`, `market_data_pipeline.py`, `market_data_validation.py`, `validation_report.py`, `parquet_store.py`, `duckdb_store.py`, `scripts/ingest_market_data.py`.
- **Milestone 3 Quantitative Analytics & EDA (Audited):**
  - `risk_free_rate.py` + `analytics/risk_free.py` — Official FRED `DGS3MO` retrieval (`1981-09-01` to `2026-12-01`) with explicit `yfinance_fallback` guard and leakage-safe backward alignment.
  - `returns.py`, `risk.py`, `efficiency.py`, `benchmark.py`, `correlation.py`, `statistics.py`, `volatility_stress.py`, `research/eda_pipeline.py`, `research/charts.py`, `scripts/run_eda_research.py`.
- **Milestone 4 Features, ML Forecasting, Anomalies & Regimes:**
  - `features/`: `returns_features.py`, `volatility_features.py`, `technical_features.py`, `volume_features.py`, `benchmark_features.py`, `feature_pipeline.py` (`43` causal features + separated 5-session target).
  - `models/forecasting/`: `splits.py` (purged expanding walk-forward + untouched test set), `baselines.py`, `forecasters.py` (`ZeroReturnBaseline`, `HistoricalMeanBaseline`, `Ridge`, `RandomForestRegressor`), `explainability.py`.
  - `models/anomaly/detector.py` — Strictly causal 60d trailing robust MAD z-score anomaly detection (`return_outlier`, `volatility_spike`, `volume_spike`, `price_range_outlier`).
  - `models/regimes/detector.py` — Development-calibrated 20d volatility tertiles (`Low`, `Normal`, `High`) with spell duration and transition probabilities.
  - `research/model_evaluation.py`, `research/model_charts.py`, `scripts/run_model_evaluation.py`.
- **Milestone 5 FastAPI Backend (`apps/api/`):**
  - Core: `config.py`, `cache.py` (`TTLCache`), `exceptions.py` (sanitized 400/404/422/503/500 handlers), `middleware.py` (`X-Request-ID`, `X-Process-Time-Ms`), `dependencies.py` (`ReadOnlyDuckDBProvider` with `DuckDBMarketStore(..., read_only=True)`), `main.py`.
  - Schemas (`apps/api/schemas/`): `common.py`, `market.py`, `analytics.py`, `forecasting.py`, `anomalies.py`, `regimes.py`.
  - Services (`apps/api/services/`): `_helpers.py`, `market_service.py`, `analytics_service.py`, `forecasting_service.py`, `anomaly_service.py`, `regime_service.py`.
  - Routers (`apps/api/routers/`): `health.py`, `market.py`, `analytics.py`, `forecasting.py`, `anomalies.py`, `regimes.py` mounted under `/api/v1`.
  - Documentation: `docs/api/README.md`, updated `docs/architecture/README.md` and `README.md`.
- **Milestone 6 Next.js Frontend (`apps/web/`):**
  - App Router Pages (`apps/web/src/app/`): `/` (Overview), `/market`, `/performance`, `/risk`, `/correlation`, `/forecasting`, `/anomalies`, `/regimes`.
  - Shared UI & Charts (`apps/web/src/components/`): `AppShell`, `WorkspaceContext`, `ControlBar`, `MetricStrip`, `DataTable`, `StateBanner`, `ChartFrame`, `TimeSeriesLineChart`, `DrawdownAreaChart`, `CorrelationHeatmap`, `RegimeTimelineChart`, `HorizontalComparisonChart`.
  - Client & Types (`apps/web/src/lib/`, `types/`, `hooks/`): Typed FastAPI client (`ApiClientError`, `AbortController`, GET TTL deduplication), financial/date formatters, session ticker persistence.
  - Documentation: `docs/frontend/README.md`, `.env.example`, updated `README.md` and `docs/architecture/README.md`.
- **Milestone 7 Portfolio Analytics (`src/market_intelligence/portfolio/`, `apps/api/`, `apps/web/`):**
  - Domain Engine (`src/market_intelligence/portfolio/`): `validation.py` (long-only weights, no silent normalization, common calendar intersection without forward-fill), `engine.py` (Buy & Hold + Monthly/Quarterly/Annual rebalancing + exact P&L/return attribution reconciliation), `analytics.py` (FRED `DGS3MO` Sharpe/Sortino/Calmar/VaR/CVaR + SPY benchmark).
  - Backend (`apps/api/`): `schemas/portfolios.py`, `services/portfolio_service.py`, `routers/portfolios.py` (`POST /api/v1/portfolios/validate`, `/analyze`, `/compare`), CORS `POST` enabled.
  - Frontend (`apps/web/src/app/portfolios/`): Builder (`page.tsx`), Overview (`overview/page.tsx`), Risk & Benchmark (`risk/page.tsx`), Comparison (`compare/page.tsx`), shared `PortfolioSubNav`, and session draft persistence.
  - Documentation: `docs/portfolio/methodology.md`, updated `docs/api/README.md`, `docs/frontend/README.md`, `docs/architecture/README.md`, and `README.md`.
- **Milestone 8 Final QA & Release Preparation:**
  - Performance optimization in `portfolio/analytics.py` (eliminated redundant `compute_efficiency_metrics` pass, cutting cold `/api/v1/portfolios/analyze` latency from `555.6 ms` to `418.9 ms`) and vectorized `dd_map` lookup in `portfolio_service.py`.
  - Added `POST /portfolios/analyze` HTTP 503 missing-DB test and frontend `AbortSignal` request-cancellation test.
  - Captured clean `1440x900` release screenshots across all 12 pages in `docs/screenshots/` and verified `0px` horizontal overflow on both `1440x900` and `390x844`.
  - Release & reproducibility docs: `docs/pipeline/README.md`, `docs/RELEASE_CHECKLIST.md`, Mermaid architecture diagram in `docs/architecture/README.md`, updated `README.md` with disclosures and screenshot gallery.

## 8. Actual Datasets & Deliverables Generated

- **Curated Prices & Actions (Milestone 2):** `7,539` rows (`AAPL`, `MSFT`, `SPY`, `2016-12-05` to `2026-12-03`) & `121` corporate actions.
- **Reference Treasury Yields (Milestone 3 Audited):** `data/reference/risk_free_rates.parquet` (`11,311` rows, official FRED `DGS3MO`, `1981-09-01` to `2026-12-01`, aligned mean `2.56%`).
- **Feature Store (Milestone 4):** `data/features/market_features.parquet` (`7,539` rows × `50` columns incl. 43 causal features + 5d target + metadata, registered in DuckDB `market_features`).
- **EDA Deliverables (`reports/eda/`):** `executive_summary.md`, `findings.md`, 15 CSV datasets, 12 PNG charts.
- **Model Evaluation Deliverables (`reports/model_evaluation/`):** `executive_summary.md`, `methodology.md`, 9 CSV datasets, 8 PNG charts.

## 9. Pending Components (Future Milestones)

- **Milestone 8+:** Financial news/sentiment intelligence and Gemini grounded research assistant.

## 10. Test & Execution Evidence

- `.venv/bin/pytest -v`: **67 passed** across unit, financial verification, leakage/purge, validation, FastAPI endpoint/503, and e2e integration suites (`90%` combined branch coverage across `src/market_intelligence` & `apps/api`).
- `.venv/bin/ruff check src tests scripts apps` & `.venv/bin/ruff format --check src tests scripts apps`: All checks passed.
- Frontend verification (`apps/web/`): `npm run typecheck` (0 errors), `npm run lint` (0 errors/warnings), `npm test` (10 Vitest tests passed incl. `AbortSignal` cancellation), `npm run build` (clean production build across all 14 routes).
- Headless Chromium live UI audit verified all 12 core + portfolio routes at both `1440x900` desktop and `390x844` mobile with zero console errors, zero failed HTTP requests, and zero horizontal overflow.
- `.venv/bin/python scripts/run_eda_research.py --refresh-rf`: Recalculated Milestone 3 with FRED `DGS3MO`.
- `.venv/bin/python scripts/run_model_evaluation.py`: Generated `43` features (`7,539` rows), evaluated 4 models across 4 purged folds + 502-day test set per ticker, detected `1,290` anomaly events, and produced 8 charts.

## 11. Known Issues & Limitations

- Five-day equity return predictability from backward-looking price/volume features is inherently weak (held-out $R^2$ is near zero or negative across most ticker-model pairs); models are strictly research baselines, not trading signals.
- `yfinance` remains an unofficial price source; FRED `DGS3MO` lags by 1–2 business days (handled causally via backward alignment).

## 12. Next Milestone

- **Project Release Candidate (`v0.1.0` proposed):** Milestones 1–8 complete; awaiting user review before any commit, tag, or future milestone work.

## 13. Git Status and Push Authorisation Status

- **Commit Status:** No commits created; all Milestone 1–8 changes remain reviewable in the local working tree.
- **Push Authorisation:** Not authorised; no push performed.
