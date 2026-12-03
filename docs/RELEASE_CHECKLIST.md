# Release Readiness Checklist (Milestone 8)

Proposed candidate tag (for future manual release, not yet created): **`v0.1.0`**

## Architecture & Engineering Checks
- [x] Python 3.12 virtual environment resolves cleanly from `pyproject.toml` (`pip install -e ".[dev]"`).
- [x] Node v20+ / TypeScript 5.8 / Next.js 16 dependency lockfile (`apps/web/package-lock.json`) present and reproducible.
- [x] DuckDB views (`curated_market_prices`, `curated_corporate_actions`, `quarantined_market_prices`, `data_availability`, `reference_risk_free_rates`, `market_features`) readable in `read_only=True` mode by FastAPI.
- [x] Portfolio engine matches M3 return/risk math (`reconciliation_dollar_diff < 1e-10`) across Buy & Hold and Monthly/Quarterly/Annual rebalancing.

## Quality & Security Gates
- [x] `.venv/bin/ruff check src tests scripts apps` passes (`0` errors).
- [x] `.venv/bin/ruff format --check src tests scripts apps` passes.
- [x] `.venv/bin/pytest --cov=market_intelligence --cov=apps.api` passes all tests (`>= 90%` combined coverage, offline tests only).
- [x] `apps/web`: `npm run typecheck`, `npm run lint`, `npm test`, and `npm run build` all pass cleanly.
- [x] CORS explicitly restricts origins (`API_CORS_ORIGINS`; rejects wildcard `"*"` when credentials enabled).
- [x] API error payloads sanitize stack traces and local filesystem paths across `400`/`404`/`422`/`500`/`503`.
- [x] No API keys or `.env` files committed.

## Visual & Documentation Checks
- [x] All 12 dashboard pages verified live in Chromium across `1440x900` desktop and `390x844` mobile viewports with `0` horizontal overflow and `0` console/HTTP errors.
- [x] Clean release screenshots saved under `docs/screenshots/`.
- [x] `README.md`, `PROJECT_STATE.md`, `docs/architecture/README.md`, `docs/api/README.md`, `docs/frontend/README.md`, `docs/pipeline/README.md`, and `docs/portfolio/methodology.md` reviewed and accurate.
- [x] Limitations honestly disclosed (unserialized live ML forecast status = `unavailable`; hypothetical portfolio simulations exclude fees/taxes/slippage).
