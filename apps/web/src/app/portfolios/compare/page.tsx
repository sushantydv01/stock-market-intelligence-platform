"use client";

import React, { useMemo, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { TimeSeriesLineChart } from "@/components/charts/TimeSeriesLineChart";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { PortfolioSubNav } from "@/components/portfolio/PortfolioSubNav";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { comparePortfolios } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatCurrency,
  formatInteger,
  formatPercent,
  formatRatio,
  formatSignedCurrencyChange,
  valueToneClass,
} from "@/lib/formatting/numbers";
import type { PortfolioComparisonItem, RebalancingStrategy } from "@/types/api";

interface CompareDraftConfig {
  name: string;
  weightsPct: Record<string, string>;
}

const DEFAULT_COMPARE_CONFIGS: CompareDraftConfig[] = [
  { name: "Portfolio A (40/35/25)", weightsPct: { AAPL: "40", MSFT: "35", SPY: "25" } },
  { name: "Portfolio B (25/25/50)", weightsPct: { AAPL: "25", MSFT: "25", SPY: "50" } },
  { name: "Portfolio C (20/20/60)", weightsPct: { AAPL: "20", MSFT: "20", SPY: "60" } },
];

const COMPARE_COLORS = ["#12385b", "#157347", "#9a5b13", "#6d28d9", "#0f766e", "#b42318"];

export default function PortfolioComparePage() {
  const { tickers, refreshSeq } = useWorkspace();
  const universe = useMemo(
    () => (tickers.length > 0 ? tickers.map((t) => t.ticker) : ["AAPL", "MSFT", "SPY"]),
    [tickers],
  );
  const anchorDate = tickers[0]?.latest_date;

  const [configs, setConfigs] = useState<CompareDraftConfig[]>(DEFAULT_COMPARE_CONFIGS);
  const [strategy, setStrategy] = useState<RebalancingStrategy>("buy_and_hold");
  const [initialCapital, setInitialCapital] = useState<string>("10000");
  const [preset, setPreset] = useState<DateRangePreset>("ALL");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [chartMode, setChartMode] = useState<"value" | "index">("value");
  const [submittedPayload, setSubmittedPayload] = useState<{
    portfolios: Array<{ name: string; allocations: Array<{ ticker: string; weight: number }> }>;
    initial_capital: number;
    rebalancing_strategy: RebalancingStrategy;
    start_date?: string;
    end_date?: string;
    benchmark: string;
    max_points: number;
  }>(() => ({
    portfolios: DEFAULT_COMPARE_CONFIGS.map((c) => ({
      name: c.name,
      allocations: Object.entries(c.weightsPct).map(([ticker, pct]) => ({
        ticker,
        weight: Number(pct) / 100,
      })),
    })),
    initial_capital: 10000,
    rebalancing_strategy: "buy_and_hold",
    benchmark: "SPY",
    max_points: 400,
  }));

  const validationErrors = useMemo(() => {
    const errs: string[] = [];
    if (configs.length < 2) errs.push("Provide at least 2 portfolio configurations.");
    const cap = Number(initialCapital);
    if (!Number.isFinite(cap) || cap <= 0) errs.push("Initial capital must be greater than $0.");
    const names = new Set<string>();
    for (const cfg of configs) {
      const trimmed = cfg.name.trim();
      if (!trimmed) errs.push("Every portfolio needs a non-empty name.");
      if (names.has(trimmed)) errs.push(`Duplicate portfolio name '${trimmed}'.`);
      names.add(trimmed);
      let sum = 0;
      for (const t of universe) {
        const w = Number(cfg.weightsPct[t] ?? "0");
        if (!Number.isFinite(w) || w < 0 || w > 100) {
          errs.push(`${trimmed}: invalid weight for ${t}.`);
        }
        sum += w;
      }
      if (Math.abs(sum - 100) > 0.01) {
        errs.push(`${trimmed}: weights sum to ${sum.toFixed(2)}% (must be 100.00%).`);
      }
    }
    return errs;
  }, [configs, initialCapital, universe]);

  const query = useApiQuery(
    (signal, bypass) => comparePortfolios(submittedPayload, { signal, bypassCache: bypass }),
    [submittedPayload, refreshSeq],
  );

  const applyPreset = (p: DateRangePreset) => {
    setPreset(p);
    const bounds = computePresetDateRange(anchorDate, p);
    setCustomStart(bounds.startDate ?? "");
    setCustomEnd(bounds.endDate ?? "");
  };

  const runComparison = () => {
    if (validationErrors.length > 0) return;
    setSubmittedPayload({
      portfolios: configs.map((c) => ({
        name: c.name.trim(),
        allocations: universe.map((t) => ({
          ticker: t,
          weight: (Number(c.weightsPct[t] ?? "0") || 0) / 100,
        })),
      })),
      initial_capital: Number(initialCapital),
      rebalancing_strategy: strategy,
      start_date: customStart || undefined,
      end_date: customEnd || undefined,
      benchmark: "SPY",
      max_points: 400,
    });
  };

  const chartSeries = useMemo(
    () =>
      (query.data?.portfolios ?? []).map((p, idx) => ({
        key: p.name,
        label: p.name,
        color: COMPARE_COLORS[idx % COMPARE_COLORS.length] ?? "#12385b",
      })),
    [query.data],
  );

  const chartData = useMemo(() => {
    const portfolios = query.data?.portfolios ?? [];
    if (portfolios.length === 0) return [];
    const baseSeries = portfolios[0]?.value_series ?? [];
    return baseSeries.map((pt, i) => {
      const vals: Record<string, number | null> = {};
      for (const p of portfolios) {
        const entry = p.value_series[i];
        vals[p.name] = entry ? (chartMode === "value" ? entry.value : entry.index) : null;
      }
      return { date: pt.date, values: vals };
    });
  }, [query.data, chartMode]);

  const tableCols: ColumnDef<PortfolioComparisonItem>[] = [
    {
      key: "name",
      header: "Configuration",
      sortValue: (r) => r.name,
      render: (r) => <span className="font-semibold text-[var(--text-primary)]">{r.name}</span>,
    },
    {
      key: "mix",
      header: "Target Weights",
      render: (r) => (
        <span className="font-mono text-[11px] text-[var(--text-secondary)]">
          {r.allocations.map((a) => `${a.ticker} ${(a.target_weight * 100).toFixed(0)}%`).join(" / ")}
        </span>
      ),
    },
    {
      key: "latest_value",
      header: "Latest Value",
      align: "right",
      sortValue: (r) => r.performance.latest_value,
      render: (r) => formatCurrency(r.performance.latest_value),
    },
    {
      key: "gain_loss",
      header: "Gain / Loss",
      align: "right",
      sortValue: (r) => r.performance.absolute_gain_loss,
      render: (r) => (
        <span className={valueToneClass(r.performance.absolute_gain_loss)}>
          {formatSignedCurrencyChange(r.performance.absolute_gain_loss)}
        </span>
      ),
    },
    {
      key: "cum_ret",
      header: "Cum. Return",
      align: "right",
      sortValue: (r) => r.performance.cumulative_return,
      render: (r) => (
        <span className={`font-semibold ${valueToneClass(r.performance.cumulative_return)}`}>
          {formatPercent(r.performance.cumulative_return, 2, true)}
        </span>
      ),
    },
    {
      key: "cagr",
      header: "CAGR",
      align: "right",
      sortValue: (r) => r.performance.cagr,
      render: (r) => formatPercent(r.performance.cagr, 2, true),
    },
    {
      key: "vol",
      header: "Ann. Vol",
      align: "right",
      sortValue: (r) => r.risk.annualized_volatility,
      render: (r) => formatPercent(r.risk.annualized_volatility, 2),
    },
    {
      key: "sharpe",
      header: "Sharpe",
      align: "right",
      sortValue: (r) => r.risk.sharpe_ratio,
      render: (r) => formatRatio(r.risk.sharpe_ratio, 2),
    },
    {
      key: "max_dd",
      header: "Max DD",
      align: "right",
      sortValue: (r) => r.risk.max_drawdown,
      render: (r) => <span className="text-[var(--negative)]">{formatPercent(r.risk.max_drawdown, 2)}</span>,
    },
    {
      key: "rel_bench",
      header: "vs. SPY",
      align: "right",
      sortValue: (r) => r.benchmark_relative_return,
      render: (r) => (
        <span className={valueToneClass(r.benchmark_relative_return)}>
          {formatPercent(r.benchmark_relative_return, 2, true)}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <PortfolioSubNav />

      {/* Shared Parameters + Editable Configurations */}
      <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-4 py-2.5">
          <div>
            <h2 className="text-[13px] font-semibold">
              Multi-Allocation Comparison Configuration
            </h2>
            <p className="text-[11px] text-[var(--text-secondary)]">
              Illustrative allocations compared on identical aligned trading dates, starting capital, and rebalancing strategy (unranked).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="flex items-center gap-1.5">
              <span className="text-[var(--text-secondary)]">Capital</span>
              <input
                type="number"
                value={initialCapital}
                onChange={(e) => setInitialCapital(e.target.value)}
                className="w-24 rounded border border-[var(--border-hairline)] px-2 py-1 text-right font-mono text-xs"
              />
            </label>
            <select
              aria-label="Comparison rebalancing strategy"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as RebalancingStrategy)}
              className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 text-xs"
            >
              <option value="buy_and_hold">Buy & Hold</option>
              <option value="monthly">Monthly Rebal.</option>
              <option value="quarterly">Quarterly Rebal.</option>
              <option value="annual">Annual Rebal.</option>
            </select>
            <div className="flex gap-1">
              {(["1Y", "3Y", "5Y", "ALL"] as DateRangePreset[]).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => applyPreset(p)}
                  className={`rounded px-2 py-1 font-mono text-[11px] ${
                    preset === p
                      ? "bg-[var(--accent-navy)] text-white"
                      : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="space-y-3 p-4">
          <div className="table-scroll overflow-x-auto">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[11px] font-semibold text-[var(--text-secondary)]">
                  <th className="px-3 py-2 text-left">Portfolio Name</th>
                  {universe.map((t) => (
                    <th key={t} className="px-3 py-2 text-right font-mono">
                      {t} (%)
                    </th>
                  ))}
                  <th className="px-3 py-2 text-right">Sum</th>
                  <th className="px-3 py-2 text-right">Remove</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {configs.map((cfg, idx) => {
                  const sum = universe.reduce(
                    (acc, t) => acc + (Number(cfg.weightsPct[t] ?? "0") || 0),
                    0,
                  );
                  return (
                    <tr key={idx}>
                      <td className="px-3 py-2">
                        <input
                          type="text"
                          value={cfg.name}
                          onChange={(e) =>
                            setConfigs((prev) =>
                              prev.map((row, i) => (i === idx ? { ...row, name: e.target.value } : row)),
                            )
                          }
                          className="w-48 rounded border border-[var(--border-hairline)] px-2 py-1 text-xs font-medium"
                        />
                      </td>
                      {universe.map((t) => (
                        <td key={t} className="px-3 py-2 text-right">
                          <input
                            type="number"
                            step="1"
                            min="0"
                            max="100"
                            value={cfg.weightsPct[t] ?? "0"}
                            onChange={(e) =>
                              setConfigs((prev) =>
                                prev.map((row, i) =>
                                  i === idx
                                    ? { ...row, weightsPct: { ...row.weightsPct, [t]: e.target.value } }
                                    : row,
                                ),
                              )
                            }
                            className="w-16 rounded border border-[var(--border-hairline)] px-2 py-1 text-right font-mono text-xs"
                          />
                        </td>
                      ))}
                      <td
                        className={`px-3 py-2 text-right font-mono font-semibold ${
                          Math.abs(sum - 100) <= 0.01 ? "text-[var(--positive)]" : "text-[var(--negative)]"
                        }`}
                      >
                        {sum.toFixed(1)}%
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          disabled={configs.length <= 2}
                          onClick={() => setConfigs((prev) => prev.filter((_, i) => i !== idx))}
                          aria-label={`Remove ${cfg.name}`}
                          className="rounded p-1 text-[var(--text-secondary)] hover:text-[var(--negative)] disabled:opacity-35"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {validationErrors.length > 0 ? (
            <div className="rounded border border-[#e7b9b5] bg-[var(--negative-soft)] px-3 py-2 text-xs text-[var(--negative)]">
              {validationErrors[0]}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              disabled={configs.length >= 6}
              onClick={() =>
                setConfigs((prev) => [
                  ...prev,
                  {
                    name: `Portfolio ${String.fromCharCode(65 + prev.length)}`,
                    weightsPct: { AAPL: "34", MSFT: "33", SPY: "33" },
                  },
                ])
              }
              className="inline-flex items-center gap-1 rounded border border-[var(--border-strong)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--bg-subtle)] disabled:opacity-40"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Configuration
            </button>
            <button
              type="button"
              disabled={validationErrors.length > 0 || query.loading}
              onClick={runComparison}
              className="rounded bg-[var(--accent-navy)] px-4 py-1.5 text-xs font-semibold text-white hover:opacity-95 disabled:opacity-45"
            >
              {query.loading ? "Comparing..." : "Run Comparison"}
            </button>
          </div>
        </div>
      </section>

      {query.error ? (
        <ErrorPanel error={query.error} onRetry={() => query.refetch(true)} />
      ) : query.loading && !query.data ? (
        <LoadingPanel label="Simulating portfolio comparison trajectories..." heightClass="h-48" />
      ) : query.data ? (
        <>
          <MetricStrip
            columns={4}
            items={[
              { label: "Aligned Window", value: `${query.data.effective_start_date} → ${query.data.effective_end_date}`, sublabel: `${formatInteger(query.data.common_trading_days)} common sessions` },
              { label: "Hypothetical Capital", value: formatCurrency(query.data.initial_capital, 0), sublabel: `Strategy: ${query.data.rebalancing_strategy.replace(/_/g, " ")}` },
              { label: `Benchmark (${query.data.benchmark_summary.benchmark}) Return`, value: formatPercent(query.data.benchmark_summary.cumulative_return, 2, true), sublabel: `CAGR: ${formatPercent(query.data.benchmark_summary.cagr, 2, true)}` },
              { label: `Benchmark (${query.data.benchmark_summary.benchmark}) Max DD`, value: formatPercent(query.data.benchmark_summary.max_drawdown, 2), sublabel: `Vol: ${formatPercent(query.data.benchmark_summary.annualized_volatility, 2)}`, tone: "negative" },
            ]}
          />

          <ChartFrame
            title="Portfolio Value Trajectory Comparison"
            subtitle="All allocations evaluated over identical dates and assumptions."
            rightSlot={
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  {chartSeries.map((s) => (
                    <span key={s.key} className="inline-flex items-center gap-1.5 font-medium">
                      <span className="h-2 w-2 rounded-full" style={{ backgroundColor: s.color }} />
                      {s.label}
                    </span>
                  ))}
                </div>
                <div className="flex gap-1">
                  {(
                    [
                      { id: "value", label: "$" },
                      { id: "index", label: "Index" },
                    ] as const
                  ).map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setChartMode(m.id)}
                      className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                        chartMode === m.id
                          ? "bg-[var(--accent-navy)] text-white"
                          : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
            }
          >
            <TimeSeriesLineChart
              data={chartData}
              series={chartSeries}
              valueFormatter={(v) => formatCurrency(v, chartMode === "value" ? 0 : 1)}
              height={290}
              ariaLabel="Multi-portfolio trajectory comparison chart"
            />
          </ChartFrame>

          <section className="space-y-2">
            <h2 className="text-[13px] font-semibold">Side-by-Side Quantitative Comparison</h2>
            <DataTable
              rows={query.data.portfolios}
              columns={tableCols}
              rowKey={(r) => r.name}
            />
          </section>

          <NoticeStrip title="Research Comparison Notice" body={query.data.disclaimer} />
        </>
      ) : null}
    </div>
  );
}
