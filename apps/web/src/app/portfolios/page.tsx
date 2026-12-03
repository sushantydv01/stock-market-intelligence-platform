"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, RotateCcw, Trash2 } from "lucide-react";
import {
  DEFAULT_PORTFOLIO_DRAFT,
  useWorkspace,
  validateDraftLocal,
} from "@/components/layout/WorkspaceContext";
import { PortfolioSubNav } from "@/components/portfolio/PortfolioSubNav";
import { ErrorPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { ApiClientError, analyzePortfolio, validatePortfolio } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatInteger,
  formatPercent,
} from "@/lib/formatting/numbers";
import type {
  PortfolioValidationResponse,
  RebalancingStrategy,
  TickerCoverageItem,
} from "@/types/api";

const BAR_COLORS = ["#12385b", "#157347", "#9a5b13", "#64748b", "#0f766e", "#475569"];

const STRATEGY_DETAILS: Record<RebalancingStrategy, { title: string; summary: string }> = {
  buy_and_hold: {
    title: "Buy and Hold (Default)",
    summary:
      "Purchases initial fractional shares at Adjusted Close on day 0 and holds fixed units throughout the period. Asset weights drift naturally with market moves; zero rebalancing turnover.",
  },
  monthly: {
    title: "Monthly Rebalancing",
    summary:
      "Marks holdings to market daily and resets allocations back to exact target weights at closing Adjusted Close on the first trading session of each new calendar month.",
  },
  quarterly: {
    title: "Quarterly Rebalancing",
    summary:
      "Marks holdings to market daily and resets allocations back to exact target weights at closing Adjusted Close on the first trading session of each calendar quarter.",
  },
  annual: {
    title: "Annual Rebalancing",
    summary:
      "Marks holdings to market daily and resets allocations back to exact target weights at closing Adjusted Close on the first trading session of each new calendar year.",
  },
};

export default function PortfolioBuilderPage() {
  const router = useRouter();
  const { tickers, portfolioDraft, setPortfolioDraft, resetPortfolioDraft } = useWorkspace();
  const availableTickers = useMemo(
    () => (tickers.length > 0 ? tickers.map((t) => t.ticker) : ["AAPL", "MSFT", "SPY"]),
    [tickers],
  );
  const anchorLatestDate = tickers[0]?.latest_date;

  const [preset, setPreset] = useState<DateRangePreset>("ALL");
  const [validationResult, setValidationResult] = useState<PortfolioValidationResponse | null>(null);
  const [validating, setValidating] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [apiError, setApiError] = useState<ApiClientError | null>(null);

  const localCheck = useMemo(() => validateDraftLocal(portfolioDraft), [portfolioDraft]);

  const unusedTickers = useMemo(() => {
    const used = new Set(portfolioDraft.allocations.map((a) => a.ticker.toUpperCase()));
    return availableTickers.filter((t) => !used.has(t));
  }, [availableTickers, portfolioDraft.allocations]);

  const addAsset = () => {
    const nextTicker = unusedTickers[0];
    if (!nextTicker) return;
    setValidationResult(null);
    setPortfolioDraft((prev) => ({
      ...prev,
      allocations: [...prev.allocations, { ticker: nextTicker, weightPct: "0" }],
    }));
  };

  const removeAsset = (idx: number) => {
    if (portfolioDraft.allocations.length <= 1) return;
    setValidationResult(null);
    setPortfolioDraft((prev) => ({
      ...prev,
      allocations: prev.allocations.filter((_, i) => i !== idx),
    }));
  };

  const updateRow = (idx: number, field: "ticker" | "weightPct", val: string) => {
    setValidationResult(null);
    setPortfolioDraft((prev) => ({
      ...prev,
      allocations: prev.allocations.map((row, i) =>
        i === idx ? { ...row, [field]: field === "ticker" ? val.toUpperCase() : val } : row,
      ),
    }));
  };

  const applyPresetMix = (name: string, rows: Array<{ ticker: string; weightPct: string }>) => {
    setValidationResult(null);
    setApiError(null);
    setPortfolioDraft((prev) => ({
      ...prev,
      name,
      allocations: rows,
    }));
  };

  const applyDatePreset = (p: DateRangePreset) => {
    setPreset(p);
    setValidationResult(null);
    const bounds = computePresetDateRange(anchorLatestDate, p);
    setPortfolioDraft((prev) => ({
      ...prev,
      startDate: bounds.startDate ?? "",
      endDate: bounds.endDate ?? "",
    }));
  };

  const handleValidateServer = async () => {
    setApiError(null);
    setValidating(true);
    try {
      const payload = localCheck.payload ?? {
        name: portfolioDraft.name || "Draft Portfolio",
        allocations: portfolioDraft.allocations.map((a) => ({
          ticker: a.ticker,
          weight: Number(a.weightPct) / 100 || 0,
        })),
        initial_capital: Number(portfolioDraft.initialCapital) || 10000,
        rebalancing_strategy: portfolioDraft.strategy,
        start_date: portfolioDraft.startDate || undefined,
        end_date: portfolioDraft.endDate || undefined,
        benchmark: portfolioDraft.benchmark || "SPY",
      };
      const res = await validatePortfolio(payload);
      setValidationResult(res);
    } catch (err) {
      if (err instanceof ApiClientError) setApiError(err);
    } finally {
      setValidating(false);
    }
  };

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!localCheck.valid || !localCheck.payload) return;
    setApiError(null);
    setAnalyzing(true);
    try {
      await analyzePortfolio(localCheck.payload);
      router.push("/portfolios/overview");
    } catch (err) {
      if (err instanceof ApiClientError) setApiError(err);
    } finally {
      setAnalyzing(false);
    }
  };

  const coverageCols: ColumnDef<TickerCoverageItem>[] = [
    { key: "ticker", header: "Ticker", render: (r) => <span className="font-mono font-semibold">{r.ticker}</span> },
    {
      key: "available",
      header: "Status",
      render: (r) =>
        r.available ? (
          <span className="font-mono text-[11px] font-semibold text-[var(--positive)]">Available</span>
        ) : (
          <span className="font-mono text-[11px] font-semibold text-[var(--negative)]">Unavailable</span>
        ),
    },
    { key: "earliest", header: "Earliest Bar", render: (r) => <span className="font-mono">{r.earliest_date ?? "—"}</span> },
    { key: "latest", header: "Latest Bar", render: (r) => <span className="font-mono">{r.latest_date ?? "—"}</span> },
    { key: "rows", header: "Valid Sessions", align: "right", render: (r) => formatInteger(r.rows_in_window) },
    { key: "missing", header: "Missing in Union", align: "right", render: (r) => formatInteger(r.missing_dates_in_union) },
  ];

  const strategyInfo = STRATEGY_DETAILS[portfolioDraft.strategy];

  return (
    <div className="space-y-4">
      <PortfolioSubNav />

      {apiError ? <ErrorPanel error={apiError} /> : null}

      <form onSubmit={handleAnalyze} className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        {/* Left: Asset Weights & Allocation Bar */}
        <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] xl:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-4 py-3">
            <div>
              <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">
                Hypothetical Asset Allocations
              </h2>
              <p className="text-[11px] text-[var(--text-secondary)]">
                Long-only weights must equal exactly 100.00% (no automatic silent normalization).
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() =>
                  applyPresetMix("Hypothetical 40 / 35 / 25 Mix", DEFAULT_PORTFOLIO_DRAFT.allocations)
                }
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                40 / 35 / 25
              </button>
              <button
                type="button"
                onClick={() =>
                  applyPresetMix("Equal-Weight Sample (33.33 / 33.33 / 33.34)", [
                    { ticker: "AAPL", weightPct: "33.33" },
                    { ticker: "MSFT", weightPct: "33.33" },
                    { ticker: "SPY", weightPct: "33.34" },
                  ])
                }
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                Equal Split
              </button>
              <button
                type="button"
                onClick={() => {
                  resetPortfolioDraft();
                  setPreset("ALL");
                  setValidationResult(null);
                  setApiError(null);
                }}
                className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] px-2 py-1 text-[11px] font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
              >
                <RotateCcw className="h-3 w-3" />
                Reset
              </button>
            </div>
          </div>

          <div className="space-y-4 p-4">
            <label className="block text-xs font-medium text-[var(--text-secondary)]">
              <span>Configuration Label</span>
              <input
                type="text"
                aria-label="Portfolio configuration name"
                value={portfolioDraft.name}
                onChange={(e) =>
                  setPortfolioDraft((prev) => ({ ...prev, name: e.target.value }))
                }
                maxLength={80}
                className="mt-1 w-full rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs text-[var(--text-primary)] focus:border-[var(--accent-navy)] focus:outline-none"
              />
            </label>

            {/* Stacked Visual Allocation Bar */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-[var(--text-secondary)]">Target Allocation Mix</span>
                <span
                  className={`font-mono font-semibold tabular-nums ${
                    Math.abs(localCheck.totalPct - 100) <= 0.01
                      ? "text-[var(--positive)]"
                      : "text-[var(--negative)]"
                  }`}
                >
                  Total: {localCheck.totalPct.toFixed(2)}%
                </span>
              </div>
              <div
                aria-label="Visual allocation proportion bar"
                className="flex h-3 w-full overflow-hidden rounded-sm border border-[var(--border-hairline)] bg-[var(--bg-subtle)]"
              >
                {portfolioDraft.allocations.map((row, i) => {
                  const pct = Math.max(0, Math.min(100, Number(row.weightPct) || 0));
                  const denom = Math.max(100, localCheck.totalPct);
                  return (
                    <div
                      key={`${row.ticker}-${i}`}
                      title={`${row.ticker}: ${pct}%`}
                      style={{
                        width: `${(pct / denom) * 100}%`,
                        backgroundColor: BAR_COLORS[i % BAR_COLORS.length],
                      }}
                    />
                  );
                })}
              </div>
            </div>

            {/* Holdings rows */}
            <div className="divide-y divide-[var(--border-hairline)] rounded border border-[var(--border-hairline)]">
              <div className="grid grid-cols-12 bg-[var(--bg-subtle)] px-3 py-2 text-[11px] font-semibold text-[var(--text-secondary)]">
                <div className="col-span-5">Instrument</div>
                <div className="col-span-5 text-right">Target Weight (%)</div>
                <div className="col-span-2 text-right">Action</div>
              </div>
              {portfolioDraft.allocations.map((row, idx) => (
                <div key={idx} className="grid grid-cols-12 items-center gap-2 px-3 py-2 text-xs">
                  <div className="col-span-5 flex items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-sm"
                      style={{ backgroundColor: BAR_COLORS[idx % BAR_COLORS.length] }}
                    />
                    <select
                      aria-label={`Select ticker for holding ${idx + 1}`}
                      value={row.ticker}
                      onChange={(e) => updateRow(idx, "ticker", e.target.value)}
                      className="w-full max-w-[140px] rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-xs font-semibold text-[var(--text-primary)]"
                    >
                      {availableTickers.map((t) => (
                        <option key={t} value={t}>
                          {t}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="col-span-5 flex items-center justify-end gap-1.5">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      max="100"
                      aria-label={`Weight percentage for ${row.ticker}`}
                      value={row.weightPct}
                      onChange={(e) => updateRow(idx, "weightPct", e.target.value)}
                      className="w-24 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 py-1 text-right font-mono text-xs font-semibold tabular-nums text-[var(--text-primary)] focus:border-[var(--accent-navy)] focus:outline-none"
                    />
                    <span className="font-mono text-[11px] text-[var(--text-muted)]">%</span>
                  </div>

                  <div className="col-span-2 flex justify-end">
                    <button
                      type="button"
                      onClick={() => removeAsset(idx)}
                      disabled={portfolioDraft.allocations.length <= 1}
                      aria-label={`Remove ${row.ticker}`}
                      className="rounded p-1 text-[var(--text-secondary)] hover:bg-[var(--negative-soft)] hover:text-[var(--negative)] disabled:opacity-35"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={addAsset}
                disabled={unusedTickers.length === 0}
                className="inline-flex items-center gap-1.5 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] disabled:opacity-40"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Instrument {unusedTickers.length === 0 ? "(All Selected)" : ""}
              </button>
              <span className="text-[11px] text-[var(--text-muted)]">
                {availableTickers.length} curated assets available in DuckDB
              </span>
            </div>

            {!localCheck.valid ? (
              <div
                role="alert"
                className="rounded border border-[#e7b9b5] bg-[var(--negative-soft)] px-3 py-2 text-xs text-[var(--negative)]"
              >
                <div className="font-semibold">Configuration Validation Errors:</div>
                <ul className="mt-1 list-disc pl-4">
                  {localCheck.errors.map((err) => (
                    <li key={err}>{err}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </section>

        {/* Right: Parameters & Methodology */}
        <section className="flex flex-col justify-between rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
          <div>
            <div className="border-b border-[var(--border-hairline)] px-4 py-3">
              <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">
                Simulation Parameters
              </h2>
              <p className="text-[11px] text-[var(--text-secondary)]">
                Configure hypothetical capital, dates, and rebalancing convention.
              </p>
            </div>

            <div className="space-y-3.5 p-4 text-xs">
              <label className="block">
                <span className="font-medium text-[var(--text-secondary)]">
                  Hypothetical Starting Capital (USD)
                </span>
                <input
                  type="number"
                  min="1"
                  step="100"
                  aria-label="Hypothetical starting capital USD"
                  value={portfolioDraft.initialCapital}
                  onChange={(e) => {
                    setValidationResult(null);
                    setPortfolioDraft((prev) => ({ ...prev, initialCapital: e.target.value }));
                  }}
                  className="mt-1 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-1.5 font-mono text-xs font-semibold tabular-nums text-[var(--text-primary)]"
                />
              </label>

              <div className="space-y-1.5">
                <span className="font-medium text-[var(--text-secondary)]">Evaluation Window</span>
                <div className="flex flex-wrap gap-1">
                  {(["1Y", "3Y", "5Y", "ALL"] as DateRangePreset[]).map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => applyDatePreset(p)}
                      className={`rounded px-2 py-1 font-mono text-[11px] font-medium ${
                        preset === p
                          ? "bg-[var(--accent-navy)] text-white"
                          : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                      }`}
                    >
                      {p}
                    </button>
                  ))}
                </div>
                <div className="grid grid-cols-2 gap-2 pt-1">
                  <label className="block text-[11px] text-[var(--text-secondary)]">
                    <span>From</span>
                    <input
                      type="date"
                      aria-label="Portfolio start date"
                      value={portfolioDraft.startDate}
                      onChange={(e) => {
                        setValidationResult(null);
                        setPortfolioDraft((prev) => ({ ...prev, startDate: e.target.value }));
                      }}
                      className="mt-0.5 w-full rounded border border-[var(--border-hairline)] px-2 py-1 font-mono text-xs text-[var(--text-primary)]"
                    />
                  </label>
                  <label className="block text-[11px] text-[var(--text-secondary)]">
                    <span>To</span>
                    <input
                      type="date"
                      aria-label="Portfolio end date"
                      value={portfolioDraft.endDate}
                      onChange={(e) => {
                        setValidationResult(null);
                        setPortfolioDraft((prev) => ({ ...prev, endDate: e.target.value }));
                      }}
                      className="mt-0.5 w-full rounded border border-[var(--border-hairline)] px-2 py-1 font-mono text-xs text-[var(--text-primary)]"
                    />
                  </label>
                </div>
              </div>

              <label className="block">
                <span className="font-medium text-[var(--text-secondary)]">
                  Rebalancing Strategy
                </span>
                <select
                  aria-label="Select rebalancing strategy"
                  value={portfolioDraft.strategy}
                  onChange={(e) => {
                    setValidationResult(null);
                    setPortfolioDraft((prev) => ({
                      ...prev,
                      strategy: e.target.value as RebalancingStrategy,
                    }));
                  }}
                  className="mt-1 w-full rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-primary)]"
                >
                  <option value="buy_and_hold">Buy and Hold (Default · No Rebalancing)</option>
                  <option value="monthly">Monthly Rebalancing</option>
                  <option value="quarterly">Quarterly Rebalancing</option>
                  <option value="annual">Annual Rebalancing</option>
                </select>
              </label>

              <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-2.5 text-[11px] text-[var(--text-secondary)]">
                <div className="font-semibold text-[var(--text-primary)]">{strategyInfo.title}</div>
                <p className="mt-1">{strategyInfo.summary}</p>
                <p className="mt-1 text-[var(--text-muted)]">
                  Basis: Adjusted Close total-return proxy · Excludes commissions, slippage & taxes.
                </p>
              </div>

              <label className="block">
                <span className="font-medium text-[var(--text-secondary)]">Benchmark Index</span>
                <select
                  aria-label="Select portfolio benchmark"
                  value={portfolioDraft.benchmark}
                  onChange={(e) =>
                    setPortfolioDraft((prev) => ({ ...prev, benchmark: e.target.value }))
                  }
                  className="mt-1 w-full rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)]"
                >
                  {availableTickers.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-4 py-3">
            <button
              type="button"
              onClick={handleValidateServer}
              disabled={validating}
              className="rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-50"
            >
              {validating ? "Validating..." : "Validate Coverage"}
            </button>
            <button
              type="submit"
              disabled={!localCheck.valid || analyzing}
              className="rounded bg-[var(--accent-navy)] px-4 py-1.5 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-45"
            >
              {analyzing ? "Running Analysis..." : "Analyze Portfolio"}
            </button>
          </div>
        </section>
      </form>

      {validationResult ? (
        <section className="space-y-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[13px] font-semibold">
              Server Calendar & Coverage Diagnostics
            </h3>
            <span
              className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold ${
                validationResult.valid
                  ? "bg-[var(--positive-soft)] text-[var(--positive)]"
                  : "bg-[var(--negative-soft)] text-[var(--negative)]"
              }`}
            >
              {validationResult.valid ? "VALIDATED" : "INVALID"} · Total Weight{" "}
              {formatPercent(validationResult.total_weight, 2)}
            </span>
          </div>

          {validationResult.errors.length > 0 ? (
            <ul className="list-disc pl-5 text-xs text-[var(--negative)]">
              {validationResult.errors.map((err) => (
                <li key={err}>{err}</li>
              ))}
            </ul>
          ) : (
            <div className="grid grid-cols-2 gap-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-2 text-xs sm:grid-cols-4">
              <div>
                <span className="text-[var(--text-secondary)]">Common Range</span>
                <div className="font-mono font-semibold">
                  {validationResult.effective_start_date} → {validationResult.effective_end_date}
                </div>
              </div>
              <div>
                <span className="text-[var(--text-secondary)]">Aligned Trading Days</span>
                <div className="font-mono font-semibold">
                  {formatInteger(validationResult.common_trading_days)}
                </div>
              </div>
              <div>
                <span className="text-[var(--text-secondary)]">Excluded Sessions</span>
                <div className="font-mono font-semibold">
                  {formatInteger(validationResult.excluded_dates_count)}
                </div>
              </div>
              <div>
                <span className="text-[var(--text-secondary)]">Benchmark ({validationResult.benchmark})</span>
                <div className="font-mono font-semibold">
                  {validationResult.benchmark_available ? "Aligned" : "Unavailable"}
                </div>
              </div>
            </div>
          )}

          {validationResult.ticker_coverage.length > 0 ? (
            <DataTable
              rows={validationResult.ticker_coverage}
              columns={coverageCols}
              rowKey={(r) => r.ticker}
            />
          ) : null}
        </section>
      ) : null}

      <NoticeStrip
        title="Simulation Scope"
        body="Hypothetical portfolio backtests evaluate historical Adjusted Close price trajectories without cash deposits, dividend payouts outside adjusted prices, taxes, commissions, or slippage."
      />
    </div>
  );
}
