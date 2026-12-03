"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { TimeSeriesLineChart } from "@/components/charts/TimeSeriesLineChart";
import { useWorkspace, validateDraftLocal } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { PortfolioSubNav } from "@/components/portfolio/PortfolioSubNav";
import { EmptyPanel, ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { analyzePortfolio } from "@/lib/api/client";
import {
  formatCurrency,
  formatInteger,
  formatPercent,
  formatRatio,
  formatSignedCurrencyChange,
  valueToneClass,
} from "@/lib/formatting/numbers";
import type { AssetAllocationBreakdownItem } from "@/types/api";

export default function PortfolioOverviewPage() {
  const { portfolioDraft, refreshSeq } = useWorkspace();
  const [chartMode, setChartMode] = useState<"value" | "index">("value");

  const draftCheck = useMemo(() => validateDraftLocal(portfolioDraft), [portfolioDraft]);

  const query = useApiQuery(
    (signal, bypass) => {
      if (!draftCheck.payload) {
        return Promise.reject(new Error("Invalid portfolio allocation configuration."));
      }
      return analyzePortfolio(draftCheck.payload, { signal, bypassCache: bypass });
    },
    [draftCheck.payload, refreshSeq],
    draftCheck.valid,
  );

  const chartSeries = useMemo(() => {
    const out = [
      { key: "portfolio", label: "Portfolio", color: "#12385b" },
    ];
    if (query.data?.benchmark.available) {
      out.push({
        key: "benchmark",
        label: `Benchmark (${query.data.benchmark.benchmark})`,
        color: "#64748b",
        dashed: true,
      } as { key: string; label: string; color: string; dashed?: boolean });
    }
    return out;
  }, [query.data]);

  const chartData = useMemo(
    () =>
      (query.data?.series ?? []).map((pt) => ({
        date: pt.date,
        values: {
          portfolio: chartMode === "value" ? pt.portfolio_value : pt.portfolio_index,
          benchmark: chartMode === "value" ? pt.benchmark_value : pt.benchmark_index,
        },
      })),
    [query.data, chartMode],
  );

  const allocationCols: ColumnDef<AssetAllocationBreakdownItem>[] = [
    {
      key: "ticker",
      header: "Ticker",
      sortValue: (r) => r.ticker,
      render: (r) => <span className="font-mono font-semibold">{r.ticker}</span>,
    },
    {
      key: "target_weight",
      header: "Target Weight",
      align: "right",
      sortValue: (r) => r.target_weight,
      render: (r) => formatPercent(r.target_weight, 2),
    },
    {
      key: "current_weight",
      header: "Latest Market Weight",
      align: "right",
      sortValue: (r) => r.current_weight,
      render: (r) => <span className="font-semibold">{formatPercent(r.current_weight, 2)}</span>,
    },
    {
      key: "weight_drift",
      header: "Weight Drift",
      align: "right",
      sortValue: (r) => r.weight_drift,
      render: (r) => (
        <span className={valueToneClass(r.weight_drift)}>{formatPercent(r.weight_drift, 2, true)}</span>
      ),
    },
    {
      key: "units",
      header: "Units (Start → End)",
      align: "right",
      render: (r) => (
        <span className="text-[var(--text-secondary)]">
          {r.initial_units.toFixed(2)} → {r.latest_units.toFixed(2)}
        </span>
      ),
    },
    {
      key: "latest_value",
      header: "Latest Market Value",
      align: "right",
      sortValue: (r) => r.latest_value,
      render: (r) => formatCurrency(r.latest_value),
    },
    {
      key: "asset_cumulative_return",
      header: "Asset Cum. Return",
      align: "right",
      sortValue: (r) => r.asset_cumulative_return,
      render: (r) => (
        <span className={valueToneClass(r.asset_cumulative_return)}>
          {formatPercent(r.asset_cumulative_return, 2, true)}
        </span>
      ),
    },
  ];

  const contribCols: ColumnDef<AssetAllocationBreakdownItem>[] = [
    {
      key: "ticker",
      header: "Ticker",
      sortValue: (r) => r.ticker,
      render: (r) => <span className="font-mono font-semibold">{r.ticker}</span>,
    },
    {
      key: "target_weight",
      header: "Target Weight",
      align: "right",
      sortValue: (r) => r.target_weight,
      render: (r) => formatPercent(r.target_weight, 2),
    },
    {
      key: "asset_cum",
      header: "Asset Cum. Return",
      align: "right",
      sortValue: (r) => r.asset_cumulative_return,
      render: (r) => formatPercent(r.asset_cumulative_return, 2, true),
    },
    {
      key: "contribution_return",
      header: "Contribution to Return",
      align: "right",
      sortValue: (r) => r.contribution_return,
      render: (r) => (
        <span className={`font-semibold ${valueToneClass(r.contribution_return)}`}>
          {formatPercent(r.contribution_return, 2, true)}
        </span>
      ),
    },
    {
      key: "contribution_dollar",
      header: "Contribution to P&L ($)",
      align: "right",
      sortValue: (r) => r.contribution_dollar,
      render: (r) => (
        <span className={`font-semibold ${valueToneClass(r.contribution_dollar)}`}>
          {formatSignedCurrencyChange(r.contribution_dollar)}
        </span>
      ),
    },
    {
      key: "contribution_share",
      header: "Share of Total Gain",
      align: "right",
      sortValue: (r) => r.contribution_share_of_gain,
      render: (r) => formatPercent(r.contribution_share_of_gain, 1),
    },
  ];

  if (!draftCheck.valid) {
    return (
      <div className="space-y-4">
        <PortfolioSubNav />
        <EmptyPanel
          title="Portfolio configuration requires valid weights"
          description={draftCheck.errors.join(" ")}
        />
        <div className="flex justify-center">
          <Link
            href="/portfolios"
            className="rounded bg-[var(--accent-navy)] px-4 py-2 text-xs font-semibold text-white"
          >
            Open Portfolio Builder
          </Link>
        </div>
      </div>
    );
  }

  const d = query.data;

  return (
    <div className="space-y-4">
      <PortfolioSubNav
        rightAction={
          <Link href="/portfolios" className="font-medium text-[var(--accent-navy)] hover:underline">
            Edit Builder
          </Link>
        }
      />

      {query.error ? (
        <ErrorPanel error={query.error} onRetry={() => query.refetch(true)} />
      ) : query.loading && !d ? (
        <LoadingPanel label="Simulating historical portfolio performance..." heightClass="h-48" />
      ) : d ? (
        <>
          <MetricStrip
            columns={6}
            items={[
              {
                label: "Hypothetical Initial Capital",
                value: formatCurrency(d.performance.initial_value, 2),
                sublabel: `${d.effective_start_date} start`,
              },
              {
                label: "Latest Portfolio Value",
                value: formatCurrency(d.performance.latest_value, 2),
                sublabel: `${d.effective_end_date} (${formatInteger(d.common_trading_days)}d)`,
              },
              {
                label: "Absolute Gain / Loss",
                value: formatSignedCurrencyChange(d.performance.absolute_gain_loss, 2),
                sublabel: `Bench: ${formatCurrency(d.benchmark.latest_value, 2)}`,
                tone: d.performance.absolute_gain_loss >= 0 ? "positive" : "negative",
              },
              {
                label: "Cumulative Total Return",
                value: formatPercent(d.performance.cumulative_return, 2, true),
                sublabel: d.benchmark.available
                  ? `SPY: ${formatPercent(d.benchmark.cumulative_return, 2, true)}`
                  : undefined,
                tone: d.performance.cumulative_return >= 0 ? "positive" : "negative",
              },
              {
                label: "CAGR (Geometric)",
                value: formatPercent(d.performance.cagr, 2, true),
                sublabel: `Vol: ${formatPercent(d.performance.annualized_volatility, 2)}`,
                tone: (d.performance.cagr ?? 0) >= 0 ? "positive" : "negative",
              },
              {
                label: "Maximum Drawdown",
                value: formatPercent(d.performance.max_drawdown, 2),
                sublabel: d.performance.max_drawdown_date ?? undefined,
                tone: "negative",
              },
            ]}
          />

          <ChartFrame
            title={`${d.portfolio_name} — Historical Portfolio Value Trajectory`}
            subtitle={`Strategy: ${d.methodology.rebalancing_strategy.replace(/_/g, " ")} · Rebalances: ${d.methodology.rebalance_count} · Turnover: ${formatPercent(d.methodology.total_turnover, 1)}`}
            rightSlot={
              <div className="flex items-center gap-1" role="group" aria-label="Chart y-axis mode">
                {(
                  [
                    { id: "value", label: "Dollar Value ($)" },
                    { id: "index", label: "Normalized ($100)" },
                  ] as const
                ).map((mode) => (
                  <button
                    key={mode.id}
                    type="button"
                    onClick={() => setChartMode(mode.id)}
                    className={`rounded px-2.5 py-1 text-[11px] font-medium ${
                      chartMode === mode.id
                        ? "bg-[var(--accent-navy)] text-white"
                        : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {mode.label}
                  </button>
                ))}
              </div>
            }
            footer={d.methodology.rebalancing_convention}
          >
            <TimeSeriesLineChart
              data={chartData}
              series={chartSeries}
              valueFormatter={(v) => formatCurrency(v, chartMode === "value" ? 0 : 1)}
              height={300}
              ariaLabel="Historical portfolio value versus benchmark chart"
            />
          </ChartFrame>

          <section className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[13px] font-semibold">
                Allocation Breakdown & Market Weight Drift
              </h2>
              <span className="text-[11px] text-[var(--text-secondary)]">
                Current weights reflect market-value changes (never simply repeating targets)
              </span>
            </div>
            <DataTable
              rows={d.allocations}
              columns={allocationCols}
              rowKey={(r) => r.ticker}
              initialSortKey="current_weight"
              initialSortDir="desc"
            />
          </section>

          <section className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-[13px] font-semibold">
                Asset Contribution to Return & Dollar Gain/Loss
              </h2>
              <span className="font-mono text-[11px] text-[var(--positive)]">
                Reconciled Sum: {formatSignedCurrencyChange(d.performance.absolute_gain_loss)} (Diff:{" "}
                {formatCurrency(d.methodology.reconciliation_dollar_diff, 4)})
              </span>
            </div>
            <DataTable
              rows={d.allocations}
              columns={contribCols}
              rowKey={(r) => r.ticker}
              initialSortKey="contribution_dollar"
              initialSortDir="desc"
            />
          </section>

          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-[13px] font-semibold">Portfolio Risk Snapshot</h2>
              <Link
                href="/portfolios/risk"
                className="text-xs font-medium text-[var(--accent-navy)] hover:underline"
              >
                Open Full Portfolio Risk & Drawdowns
              </Link>
            </div>
            <MetricStrip
              columns={5}
              items={[
                { label: "Annualized Volatility", value: formatPercent(d.risk.annualized_volatility, 2) },
                { label: "Sharpe Ratio", value: formatRatio(d.risk.sharpe_ratio, 2), sublabel: d.risk.risk_free_source ?? "RF unavailable" },
                { label: "Sortino Ratio", value: formatRatio(d.risk.sortino_ratio, 2) },
                { label: "Historical 95% VaR", value: formatPercent(d.risk.var_95, 2), tone: "negative" },
                { label: "Historical 95% CVaR", value: formatPercent(d.risk.cvar_95, 2), tone: "negative" },
              ]}
            />
          </section>

          <NoticeStrip title="Methodology Disclaimer" body={d.methodology.disclaimer} />
        </>
      ) : null}
    </div>
  );
}
