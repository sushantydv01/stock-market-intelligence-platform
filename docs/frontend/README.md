# Next.js Frontend Architecture & Guide (Milestones 6–7)

Quantitative research interface built with **Next.js (App Router)**, **TypeScript (strict mode)**, **Tailwind CSS v4**, and bespoke responsive **SVG analytical charts**, consuming the Milestone 5/7 FastAPI `/api/v1` REST API.

---

## Implemented Stack & Directory Layout (`apps/web/`)

```text
apps/web/
├── .env.example                 # NEXT_PUBLIC_API_BASE_URL configuration
├── package.json                 # Next 16, React 19, TypeScript 5.8, Tailwind v4, Lucide, Vitest
├── tsconfig.json                # strict=true, noUncheckedIndexedAccess=true
├── vitest.config.ts
├── src/
│   ├── app/
│   │   ├── layout.tsx           # Inter + JetBrains Mono fonts, WorkspaceProvider, AppShell
│   │   ├── page.tsx             # Page 1: Market Overview
│   │   ├── market/page.tsx      # Page 2: Market Data & Corporate Actions
│   │   ├── performance/page.tsx # Page 3: Performance Analytics & CAPM Benchmark
│   │   ├── risk/page.tsx        # Page 4: Risk Analytics, VaR/CVaR & Drawdowns
│   │   ├── correlation/page.tsx # Page 5: Cross-Asset Pearson/Spearman & Rolling Correlation
│   │   ├── forecasting/page.tsx # Page 6: 5-Day Return Forecast Research & Benchmarks
│   │   ├── anomalies/page.tsx   # Page 7: Causal Market Anomalies Explorer
│   │   ├── regimes/page.tsx     # Page 8: Descriptive Volatility Regimes & Transitions
│   │   └── portfolios/          # Milestone 7 Portfolio Analytics (Builder, Overview, Risk, Compare)
│   ├── components/
│   │   ├── charts/              # ChartFrame, TimeSeriesLineChart, DrawdownAreaChart, CorrelationHeatmap, RegimeTimelineChart, HorizontalComparisonChart
│   │   ├── filters/             # ControlBar (ticker selector, date presets, custom bounds, refresh)
│   │   ├── layout/              # AppShell (responsive sidebar + mobile drawer) & WorkspaceContext
│   │   ├── metrics/             # MetricStrip (tabular numeric hairline grids)
│   │   ├── portfolio/           # PortfolioSubNav (session draft navigation & validation status)
│   │   ├── states/              # LoadingPanel, ErrorPanel (503/network retry), EmptyPanel, NoticeStrip
│   │   └── tables/              # DataTable (sortable, paginated, overflow-contained)
│   ├── hooks/                   # useApiQuery (AbortController race protection + TTL cache bypass)
│   ├── lib/
│   │   ├── api/client.ts        # Typed FastAPI client + ApiClientError + short GET deduplication
│   │   └── formatting/numbers.ts
│   └── types/api.ts             # TypeScript contracts mirroring apps/api/schemas/*.py
└── tests/                       # Vitest unit tests for formatting & API client contracts
```

---

## Setup & Execution Commands

Run all commands from the inner Git repository root (`Stock_Market_Analysis/`):

### 1. Install Frontend Dependencies
```bash
cd apps/web
npm install
```

### 2. Configure API Environment URL
```bash
cp apps/web/.env.example apps/web/.env.local
# Default value in apps/web/.env.example:
# NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

### 3. Start the Backend & Frontend Locally
Terminal 1 — FastAPI (single worker for 8 GB unified memory):
```bash
.venv/bin/python -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Terminal 2 — Next.js Frontend:
```bash
cd apps/web
npm run dev
```

Open `http://127.0.0.1:3000` (or `http://localhost:3000`, both permitted by default `API_CORS_ORIGINS`).

---

## Verification & Quality Commands

```bash
cd apps/web
npm run typecheck   # tsc --noEmit (strict TypeScript)
npm run lint        # ESLint (eslint-config-next/core-web-vitals + typescript)
npm test            # Vitest unit tests (formatting + API client contracts)
npm run build       # Production Next.js build
```

---

## Known Limitations & Design Boundaries

- **Live Forecasting Status:** Because Milestone 4 persisted held-out evaluation reports without serialized `.joblib` deployment artifacts, `/forecasting` accurately displays `status="unavailable"` for live predictions while presenting full out-of-sample evaluation benchmarks and baselines.
- **No Client-Side Analytics Re-Computation:** All returns, ratios, correlations, VaR/CVaR, drawdowns, anomalies, and regimes come verbatim from FastAPI `/api/v1`.
- **Non-Advisory Research Scope:** Includes no LLM/Gemini chat, news feeds, portfolio optimization, or live brokerage actions (reserved for later milestones).
