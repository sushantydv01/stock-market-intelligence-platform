"use client";

import React, { useMemo } from "react";
import Link from "next/link";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { DrawdownAreaChart } from "@/components/charts/DrawdownAreaChart";
import { HorizontalComparisonChart } from "@/components/charts/HorizontalComparisonChart";
import { TimeSeriesLineChart } from "@/components/charts/TimeSeriesLineChart";
import { useWorkspace, validateDraftLocal } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { PortfolioSubNav } from "@/components/portfolio/PortfolioSubNav";
import { EmptyPanel, ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { analyzePortfolio } from "@/lib/api/client";
import { formatInteger, formatPercent, formatRatio } from "@/lib/formatting/numbers";
import type { DrawdownEpisodeItemPortfolio } from "@/types/api";

export default function PortfolioRiskPage() {
  const { portfolioDraft, refreshSeq } = useWorkspace();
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

  const d = query.data;

  const ddSeries = useMemo(
    () =>
      (d?.series ?? []).map((pt, i) => ({
        date: pt.date,
        drawdown: pt.drawdown,
        wealth_index: pt.portfolio_index / 100,
        is_underwater: pt.drawdown < -1e-6,
        drawdown_duration_days: i,
      })),
    [d],
  );

  const rollVolData = useMemo(
    () =>
      (d?.series ?? [])
        .filter((pt) => pt.rolling_vol_20d !== null)
        .map((pt) => ({
          date: pt.date,
          values: { vol_20d: pt.rolling_vol_20d },
        })),
    [d],
  );

  const episodeCols: ColumnDef<DrawdownEpisodeItemPortfolio>[] = [
    { key: "peak_date", header: "Peak Date", sortValue: (r) => r.peak_date, render: (r) => <span className="font-mono">{r.peak_date}</span> },
    { key: "trough_date", header: "Trough Date", sortValue: (r) => r.trough_date, render: (r) => <span className="font-mono">{r.trough_date}</span> },
    { key: "recovery_date", header: "Recovery Date", sortValue: (r) => r.recovery_date ?? "", render: (r) => <span className="font-mono">{r.recovery_date ?? "Unrecovered"}</span> },
    {
      key: "max_drawdown",
      header: "Max Depth",
      align: "right",
      sortValue: (r) => r.max_drawdown,
      render: (r) => <span className="font-semibold text-[var(--negative)]">{formatPercent(r.max_drawdown, 2)}</span>,
    },
    { key: "peak_to_trough_days", header: "Peak-to-Trough", align: "right", render: (r) => `${r.peak_to_trough_days}d` },
    { key: "recovery_days", header: "Recovery", align: "right", render: (r) => (r.recovery_days !== null ? `${r.recovery_days}d` : "—") },
    { key: "total_duration_days", header: "Total Days", align: "right", render: (r) => `${r.total_duration_days}d` },
  ];

  if (!draftCheck.valid) {
    return (
      <div className="space-y-4">
        <PortfolioSubNav />
        <EmptyPanel
          title="Portfolio configuration requires valid weights"
          description={draftCheck.errors.join(" ")}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <PortfolioSubNav
        rightAction={
          <Link href="/portfolios" className="font-medium text-[var(--accent-navy)] hover:underline">
            Edit Builder
          </Link>
        }
      />

      {d ? (
        <NoticeStrip
          tone={d.risk.risk_free_source && d.risk.risk_free_coverage_pct > 0.9 ? "neutral" : "warning"}
          title="Risk-Free Reference Basis"
          body={
            d.risk.risk_free_source
              ? `Source: ${d.risk.risk_free_source.toUpperCase()} covering ${formatPercent(d.risk.risk_free_coverage_pct, 1)} of aligned portfolio return days (${d.effective_start_date} to ${d.effective_end_date}).`
              : "Risk-free yields unavailable; Sharpe, Sortino, and Treynor ratios are marked unavailable rather than approximated with zero."
          }
        />
      ) : null}

      {query.error ? (
        <ErrorPanel error={query.error} onRetry={() => query.refetch(true)} />
      ) : query.loading && !d ? (
        <LoadingPanel label="Computing portfolio risk & drawdown attribution..." heightClass="h-48" />
      ) : d ? (
        <>
          <MetricStrip
            columns={6}
            items={[
              { label: "Sharpe Ratio", value: formatRatio(d.risk.sharpe_ratio, 2), sublabel: "Excess over DGS3MO" },
              { label: "Sortino Ratio", value: formatRatio(d.risk.sortino_ratio, 2), sublabel: `Downside ${formatPercent(d.risk.downside_volatility, 2)}` },
              { label: "Calmar Ratio", value: formatRatio(d.risk.calmar_ratio, 2), sublabel: "CAGR / |Max DD|" },
              { label: "Annualized Volatility", value: formatPercent(d.risk.annualized_volatility, 2), sublabel: `Upside ${formatPercent(d.risk.upside_volatility, 2)}` },
              { label: "Historical 95% VaR", value: formatPercent(d.risk.var_95, 2), sublabel: `95% CVaR: ${formatPercent(d.risk.cvar_95, 2)}`, tone: "negative" },
              { label: "Max Drawdown", value: formatPercent(d.risk.max_drawdown, 2), sublabel: `${formatPercent(d.risk.pct_time_underwater, 1)} underwater`, tone: "negative" },
            ]}
          />

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <ChartFrame
              title="Portfolio Historical VaR & Expected Shortfall"
              subtitle="Non-parametric daily portfolio return tail quantiles"
            >
              <HorizontalComparisonChart
                items={[
                  { label: "VaR (90% Confidence)", value: Math.abs(d.risk.var_90 ?? 0), displayValue: formatPercent(d.risk.var_90, 2), color: "#64748b" },
                  { label: "CVaR / Expected Shortfall (90%)", value: Math.abs(d.risk.cvar_90 ?? 0), displayValue: formatPercent(d.risk.cvar_90, 2), color: "#475569" },
                  { label: "VaR (95% Confidence)", value: Math.abs(d.risk.var_95 ?? 0), displayValue: formatPercent(d.risk.var_95, 2), color: "#9a5b13" },
                  { label: "CVaR / Expected Shortfall (95%)", value: Math.abs(d.risk.cvar_95 ?? 0), displayValue: formatPercent(d.risk.cvar_95, 2), color: "#b42318" },
                  { label: "VaR (99% Confidence)", value: Math.abs(d.risk.var_99 ?? 0), displayValue: formatPercent(d.risk.var_99, 2), color: "#991b1b" },
                  { label: "CVaR / Expected Shortfall (99%)", value: Math.abs(d.risk.cvar_99 ?? 0), displayValue: formatPercent(d.risk.cvar_99, 2), color: "#7f1d1d" },
                ]}
              />
            </ChartFrame>

            <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
              <div className="border-b border-[var(--border-hairline)] px-4 py-2.5">
                <h2 className="text-[13px] font-semibold">
                  Benchmark Risk & CAPM Exposure ({d.benchmark.benchmark})
                </h2>
              </div>
              <div className="divide-y divide-[var(--border-hairline)] text-xs">
                {[
                  { label: "Portfolio vs. Benchmark Volatility", value: `${formatPercent(d.risk.annualized_volatility, 2)} vs. ${formatPercent(d.benchmark.annualized_volatility, 2)}` },
                  { label: "Portfolio vs. Benchmark Max DD", value: `${formatPercent(d.risk.max_drawdown, 2)} vs. ${formatPercent(d.benchmark.max_drawdown, 2)}` },
                  { label: "CAPM Beta (vs Benchmark)", value: formatRatio(d.benchmark.beta, 3) },
                  { label: "Jensen's Alpha (Annualized)", value: formatPercent(d.benchmark.jensens_alpha, 2, true) },
                  { label: "Daily Return Correlation", value: formatRatio(d.benchmark.correlation, 3) },
                  { label: "Tracking Error (Annualized)", value: formatPercent(d.benchmark.tracking_error, 2) },
                  { label: "Information Ratio", value: formatRatio(d.benchmark.information_ratio, 3) },
                  { label: "Worst Rolling 5d / 20d Portfolio Return", value: `${formatPercent(d.risk.worst_5d_return, 2)} / ${formatPercent(d.risk.worst_20d_return, 2)}` },
                  { label: "Longest Underwater Streak / Max Recovery", value: `${formatInteger(d.performance.longest_drawdown_days)}d / ${d.performance.max_recovery_days !== null ? `${d.performance.max_recovery_days}d` : "Unrecovered"}` },
                ].map((row) => (
                  <div key={row.label} className="flex items-center justify-between px-4 py-2">
                    <span className="text-[var(--text-secondary)]">{row.label}</span>
                    <span className="font-mono font-semibold tabular-nums">{row.value}</span>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <ChartFrame
              title="Portfolio Underwater Drawdown Curve"
              subtitle="Percentage below prior portfolio equity peak"
            >
              <DrawdownAreaChart series={ddSeries} height={240} />
            </ChartFrame>

            <ChartFrame
              title="Trailing 20-Day Portfolio Volatility (Annualized)"
              subtitle="Rolling √252 annualized daily standard deviation of portfolio value returns"
            >
              <TimeSeriesLineChart
                data={rollVolData}
                series={[{ key: "vol_20d", label: "20d Ann. Vol", color: "#12385b" }]}
                valueFormatter={(v) => formatPercent(v, 1)}
                height={240}
                ariaLabel="Rolling 20-day portfolio volatility chart"
              />
            </ChartFrame>
          </div>

          <section className="space-y-2">
            <h2 className="text-[13px] font-semibold">Portfolio Drawdown Episodes</h2>
            <DataTable
              rows={d.episodes}
              columns={episodeCols}
              rowKey={(ep) => String(ep.episode_id)}
              pageSize={10}
              initialSortKey="max_drawdown"
              initialSortDir="asc"
            />
          </section>

          <NoticeStrip title="Benchmark & Risk Note" body={`${d.benchmark.note} ${d.methodology.disclaimer}`} />
        </>
      ) : null}
    </div>
  );
}
