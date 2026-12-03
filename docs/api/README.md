# FastAPI Backend Reference (Milestone 5)

Versioned REST API (`v1`) exposing curated market data, Milestone 3 quantitative analytics, and Milestone 4 held-out forecasting evaluations, causal anomalies, and descriptive volatility regimes for the future Next.js frontend (`apps/web/`).

> **Important Scope Notice:** This backend is strictly a quantitative research API. It never triggers live market downloads, never retrains ML models on `GET` requests, and returns structured `unavailable` statuses rather than fabricated forecasts when no serialized model artifact is present.

---

## Architecture Overview (`apps/api/`)

- **`main.py`**: `create_app()` FastAPI application factory, lifespan cache/DuckDB lifecycle, CORS middleware, structured request logging middleware, and centralized exception handlers.
- **`config.py`**: Environment-driven `APISettings` (`API_ENV`, `API_CORS_ORIGINS`, `API_CACHE_TTL_SECONDS`, `DATA_DIR`, `REPORTS_DIR`, `MODELS_DIR`, `LOG_LEVEL`). Rejects wildcard `*` CORS origins when credentials are enabled.
- **`dependencies.py`**: Thread-safe `ReadOnlyDuckDBProvider` wrapping `DuckDBMarketStore(..., read_only=True)` under a re-entrant lock, failing cleanly with HTTP `503` if storage is absent or corrupted.
- **`cache.py`**: Lightweight bounded `TTLCache` (default `ttl_seconds=60`, `max_entries=128`) suited for 8 GB unified memory development environments without Redis overhead.
- **`exceptions.py`**: Structured `ErrorResponse` handlers for `400` (`InvalidRequestError`), `404` (`ResourceNotFoundError`), `422` (`RequestValidationError`), `503` (`StorageUnavailableError`), and sanitized `500` responses (no stack traces or local file paths leaked).
- **`schemas/`**: Pydantic v2 response contracts converting `NaN`/`Inf` cleanly to JSON `null` (`clean_float`) and ISO dates (`YYYY-MM-DD`).
- **`services/` & `routers/`**: Thin HTTP routers delegating exclusively to service classes reusing `market_intelligence` analytical and ML engines.

---

## Local Startup Command (Single Worker)

Run from the inner Git repository root (`Stock_Market_Analysis/`):

```bash
.venv/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Interactive OpenAPI documentation is served at:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI Schema: `http://127.0.0.1:8000/api/v1/openapi.json`

---

## Endpoint Inventory (`/api/v1`)

### Health & Readiness
| Method | Path | Purpose | Cache |
|---|---|---|---|
| `GET` | `/api/v1/health` | Fast process liveness check returning app name, version, environment, and UTC timestamp. | Uncached |
| `GET` | `/api/v1/health/readiness` | Inspects read-only DuckDB, curated prices, FRED `DGS3MO` yields, features Parquet, evaluation CSVs, and serialized model artifacts (`ready` / `degraded` / `not_ready`). | Uncached |

### Market Data
| Method | Path | Query Parameters | Notes |
|---|---|---|---|
| `GET` | `/api/v1/market/overview` | — | Latest Adjusted Close & unadjusted raw Close snapshot + 1d changes per ticker. | Cached |
| `GET` | `/api/v1/market/tickers` | — | Curated ticker list with row counts and min/max coverage dates. | Cached |
| `GET` | `/api/v1/market/{ticker}/history` | `start_date`, `end_date`, `limit` (1–5000), `offset` (>=0) | Paginated chronological daily OHLCV + `adj_close`. |
| `GET` | `/api/v1/market/{ticker}/corporate-actions` | `start_date`, `end_date` | Chronological dividends and split events (`null` where absent). |

### Quantitative Analytics (Milestone 3)
| Method | Path | Query Parameters | Methodology Notes |
|---|---|---|---|
| `GET` | `/api/v1/analytics/{ticker}/performance` | `start_date`, `end_date` | Cumulative total return, CAGR, annualized arithmetic return, YTD, `1m`/`3m`/`6m`/`12m` returns, and win/loss ratios on `adj_close`. |
| `GET` | `/api/v1/analytics/{ticker}/risk` | `start_date`, `end_date` | Volatility, upside/downside vol, VaR/CVaR (90/95/99%), drawdown summary, and Sharpe/Sortino/Calmar aligned with FRED `DGS3MO`. |
| `GET` | `/api/v1/analytics/{ticker}/benchmark` | `benchmark` (default `SPY`), `start_date`, `end_date` | CAPM beta, Jensen's alpha, tracking error, information ratio, upside/downside beta & correlation. |
| `GET` | `/api/v1/analytics/correlation` | `tickers` (repeatable or CSV), `start_date`, `end_date`, `rolling_window` (5–252) | Pearson & Spearman correlations strictly on aligned daily `adj_close` returns (never nominal prices). |
| `GET` | `/api/v1/analytics/{ticker}/drawdown` | `start_date`, `end_date`, `max_points` (20–5000) | Peak-to-trough-to-recovery episodes + downsampled drawdown curve always preserving trough minima. |

### Forecasting & Evaluation (Milestone 4)
| Method | Path | Query Parameters | Notes |
|---|---|---|---|
| `GET` | `/api/v1/forecasting/{ticker}/latest` | — | Checks `models/` for serialized artifacts. Returns `status="unavailable"` with evaluation benchmarks and disclaimer when none exist. Never retrains on `GET`. |
| `GET` | `/api/v1/forecasting/{ticker}/evaluation` | — | Chronological held-out test metrics and Zero-Return / Historical-Mean baseline comparisons. |
| `GET` | `/api/v1/forecasting/comparison` | `tickers` (optional filter) | Multi-ticker held-out comparison across all models and baselines. |

### Causal Anomalies & Volatility Regimes (Milestone 4)
| Method | Path | Query Parameters | Notes |
|---|---|---|---|
| `GET` | `/api/v1/anomalies` | `ticker`, `start_date`, `end_date`, `anomaly_type`, `min_severity`, `limit`, `offset` | Trailing 60d robust MAD outliers sorted newest/highest severity first. |
| `GET` | `/api/v1/anomalies/summary` | — | Aggregate anomaly counts by ticker and category (`return_outlier`, `volume_spike`, `volatility_spike`). |
| `GET` | `/api/v1/regimes/{ticker}/history` | `start_date`, `end_date`, `limit`, `offset` | Full-series development-calibrated trailing 20d volatility tertile classifications (`Low`, `Normal`, `High`). |
| `GET` | `/api/v1/regimes/{ticker}/summary` | — | Per-regime frequency, duration, realized return/vol, and row-normalized transition matrix. |

### Portfolio Analytics (Milestone 7)
| Method | Path | Body / Purpose | Notes |
|---|---|---|---|
| `POST` | `/api/v1/portfolios/validate` | `PortfolioAnalyzeRequest` | Validates weights (no silent normalization), duplicates, calendar overlap, excluded dates, and benchmark presence. |
| `POST` | `/api/v1/portfolios/analyze` | `PortfolioAnalyzeRequest` | Simulates Buy & Hold or Monthly/Quarterly/Annual rebalancing over Adjusted Close, returning P&L/return attribution, FRED `DGS3MO` risk, drawdowns, and SPY benchmark comparison. |
| `POST` | `/api/v1/portfolios/compare` | `PortfolioCompareRequest` | Compares 2–6 allocations over identical aligned dates, initial capital, benchmark, and rebalancing rules. |

---

## Research & Methodology Disclaimers

- All forecasting, anomaly, and volatility regime responses embed explicit non-advisory research disclaimers.
- Financial metrics keep Adjusted Close and unadjusted raw Close distinct; correlations use aligned daily returns; excess-return ratios use backward-aligned FRED `DGS3MO` yields without zero fabrication.
