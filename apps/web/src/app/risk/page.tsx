"use client";

import React, { useMemo, useState } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { DrawdownAreaChart } from "@/components/charts/DrawdownAreaChart";
import { HorizontalComparisonChart } from "@/components/charts/HorizontalComparisonChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { fetchDrawdown, fetchRisk } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatInteger,
  formatPercent,
  formatRatio,
} from "@/lib/formatting/numbers";
import type { DrawdownEpisodeItem } from "@/types/api";

export default function RiskAnalyticsPage() {
  const { tickers, selectedTicker, setSelectedTicker, refreshWorkspace, refreshSeq } =
    useWorkspace();
  const [preset, setPreset] = useState<DateRangePreset>("ALL");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  const anchorDate = useMemo(
    () => tickers.find((t) => t.ticker === selectedTicker)?.latest_date,
    [tickers, selectedTicker],
  );

  const effectiveRange = useMemo(() => {
    if (customStart || customEnd) {
      return { startDate: customStart || undefined, endDate: customEnd || undefined };
    }
    return computePresetDateRange(anchorDate, preset);
  }, [customStart, customEnd, anchorDate, preset]);

  const riskQuery = useApiQuery(
    (signal, bypass) =>
      fetchRisk(selectedTicker, effectiveRange, { signal, bypassCache: bypass }),
    [selectedTicker, effectiveRange.startDate, effectiveRange.endDate, refreshSeq],
  );

  const ddQuery = useApiQuery(
    (signal, bypass) =>
      fetchDrawdown(
        selectedTicker,
        { ...effectiveRange, maxPoints: 500 },
        { signal, bypassCache: bypass },
      ),
    [selectedTicker, effectiveRange.startDate, effectiveRange.endDate, refreshSeq],
  );

  const episodeColumns: ColumnDef<DrawdownEpisodeItem>[] = [
    { key: "peak_date", header: "Peak Date", sortValue: (r) => r.peak_date, render: (r) => <span className="font-mono">{r.peak_date}</span> },
    { key: "trough_date", header: "Trough Date", sortValue: (r) => r.trough_date, render: (r) => <span className="font-mono">{r.trough_date}</span> },
    { key: "recovery_date", header: "Recovery Date", sortValue: (r) => r.recovery_date ?? "", render: (r) => <span className="font-mono">{r.recovery_date ?? "Unrecovered"}</span> },
    {
      key: "max_drawdown",
      header: "Max Depth",
      align: "right",
      sortValue: (r) => r.max_drawdown,
      render: (r) => <span className="text-[var(--negative)] font-semibold">{formatPercent(r.max_drawdown, 2)}</span>,
    },
    { key: "peak_to_trough_days", header: "Peak-to-Trough", align: "right", sortValue: (r) => r.peak_to_trough_days, render: (r) => `${r.peak_to_trough_days}d` },
    { key: "recovery_days", header: "Recovery", align: "right", sortValue: (r) => r.recovery_days, render: (r) => (r.recovery_days !== null ? `${r.recovery_days}d` : "—") },
    { key: "total_duration_days", header: "Total Days", align: "right", sortValue: (r) => r.total_duration_days, render: (r) => `${r.total_duration_days}d` },
  ];

  const r = riskQuery.data;

  return (
    <div className="space-y-4">
      <ControlBar
        tickers={tickers}
        selectedTicker={selectedTicker}
        onSelectTicker={setSelectedTicker}
        preset={preset}
        onSelectPreset={(p) => {
          setCustomStart("");
          setCustomEnd("");
          setPreset(p);
        }}
        startDate={customStart || (effectiveRange.startDate ?? "")}
        endDate={customEnd || (effectiveRange.endDate ?? "")}
        onStartDateChange={setCustomStart}
        onEndDateChange={setCustomEnd}
        onRefresh={() => {
          refreshWorkspace();
          riskQuery.refetch(true);
          ddQuery.refetch(true);
        }}
      />

      {r ? (
        <NoticeStrip
          tone={r.risk_free_source && r.risk_free_coverage_pct > 0.9 ? "neutral" : "warning"}
          title="Risk-Free Yield Basis"
          body={
            r.risk_free_source
              ? `Source: ${r.risk_free_source.toUpperCase()} (3-Month US Treasury Constant Maturity), backward-aligned over ${formatPercent(r.risk_free_coverage_pct, 1)} of trading sessions (${r.start_date} to ${r.end_date}).`
              : "Risk-free reference yields unavailable; efficiency ratios requiring excess returns are intentionally left uncomputed rather than defaulted to zero."
          }
        />
      ) : null}

      {riskQuery.error ? (
        <ErrorPanel error={riskQuery.error} onRetry={() => riskQuery.refetch(true)} />
      ) : riskQuery.loading && !r ? (
        <LoadingPanel label={`Calculating quantitative risk metrics for ${selectedTicker}...`} heightClass="h-28" />
      ) : r ? (
        <MetricStrip
          columns={6}
          items={[
            { label: "Sharpe Ratio", value: formatRatio(r.sharpe_ratio, 2), sublabel: "Excess over FRED DGS3MO" },
            { label: "Sortino Ratio", value: formatRatio(r.sortino_ratio, 2), sublabel: `Downside Vol ${formatPercent(r.downside_volatility, 2)}` },
            { label: "Calmar Ratio", value: formatRatio(r.calmar_ratio, 2), sublabel: "CAGR / |Max Drawdown|" },
            { label: "Annualized Volatility", value: formatPercent(r.annualized_volatility, 2), sublabel: `Upside ${formatPercent(r.upside_volatility, 2)}` },
            { label: "Historical 95% VaR", value: formatPercent(r.var_95, 2), sublabel: `95% CVaR: ${formatPercent(r.cvar_95, 2)}`, tone: "negative" },
            { label: "Max Drawdown", value: formatPercent(r.max_drawdown, 2), sublabel: `${formatPercent(r.pct_time_underwater, 1)} time underwater`, tone: "negative" },
          ]}
        />
      ) : null}

      {r ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ChartFrame
            title="Daily Tail Risk Profile (Historical VaR & Expected Shortfall)"
            subtitle="Empirical non-parametric quantiles computed over daily Adjusted Close returns."
          >
            <HorizontalComparisonChart
              items={[
                { label: "Historical VaR (90% Confidence)", value: Math.abs(r.var_90 ?? 0), displayValue: formatPercent(r.var_90, 2), color: "#64748b" },
                { label: "Historical CVaR / ES (90%)", value: Math.abs(r.cvar_90 ?? 0), displayValue: formatPercent(r.cvar_90, 2), color: "#475569" },
                { label: "Historical VaR (95% Confidence)", value: Math.abs(r.var_95 ?? 0), displayValue: formatPercent(r.var_95, 2), color: "#9a5b13" },
                { label: "Historical CVaR / ES (95%)", value: Math.abs(r.cvar_95 ?? 0), displayValue: formatPercent(r.cvar_95, 2), color: "#b42318" },
                { label: "Historical VaR (99% Confidence)", value: Math.abs(r.var_99 ?? 0), displayValue: formatPercent(r.var_99, 2), color: "#991b1b" },
                { label: "Historical CVaR / ES (99%)", value: Math.abs(r.cvar_99 ?? 0), displayValue: formatPercent(r.cvar_99, 2), color: "#7f1d1d" },
              ]}
            />
          </ChartFrame>

          <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <div className="border-b border-[var(--border-hairline)] px-4 py-2.5">
              <h2 className="text-[13px] font-semibold">Drawdown & Stress Summary</h2>
            </div>
            <div className="divide-y divide-[var(--border-hairline)] text-xs">
              {[
                { label: `Maximum Drawdown (${r.max_drawdown_date ?? "—"})`, value: formatPercent(r.max_drawdown, 2) },
                { label: "Average Daily Drawdown (Full Sample)", value: formatPercent(r.average_drawdown, 2) },
                { label: "Average Underwater Drawdown", value: formatPercent(r.average_underwater_drawdown, 2) },
                { label: "Longest Underwater Streak", value: `${formatInteger(r.longest_drawdown_days)} trading days` },
                { label: "Maximum Recovery Duration", value: r.max_recovery_days !== null ? `${formatInteger(r.max_recovery_days)} trading days` : "Unrecovered" },
                { label: "Worst Rolling 5-Day Return", value: formatPercent(r.worst_5d_return, 2) },
                { label: "Worst Rolling 20-Day Return", value: formatPercent(r.worst_20d_return, 2) },
                { label: "Current 20d Volatility Percentile", value: formatPercent(r.current_vol_percentile, 1) },
              ].map((row) => (
                <div key={row.label} className="flex items-center justify-between px-4 py-2">
                  <span className="text-[var(--text-secondary)]">{row.label}</span>
                  <span className="font-mono font-semibold tabular-nums">{row.value}</span>
                </div>
              ))}
            </div>
          </section>
        </div>
      ) : null}

      <ChartFrame
        title={`${selectedTicker} Historical Drawdown Trajectory`}
        subtitle="Negative distance below running Adjusted Close peak."
      >
        {ddQuery.error ? (
          <ErrorPanel error={ddQuery.error} />
        ) : ddQuery.loading ? (
          <LoadingPanel heightClass="h-56" />
        ) : (
          <DrawdownAreaChart series={ddQuery.data?.series ?? []} height={240} />
        )}
      </ChartFrame>

      {ddQuery.data ? (
        <section className="space-y-2">
          <h2 className="text-[13px] font-semibold">Distinct Peak-to-Trough Drawdown Episodes</h2>
          <DataTable
            rows={ddQuery.data.episodes}
            columns={episodeColumns}
            rowKey={(ep) => String(ep.episode_id)}
            pageSize={10}
            initialSortKey="max_drawdown"
            initialSortDir="asc"
          />
        </section>
      ) : null}

      <NoticeStrip
        title="Risk Interpretation Disclaimer"
        body="Historical volatility, VaR, CVaR, and realized drawdown distributions describe backward-looking sample dispersion and tail events. They do not bound or predict future market losses."
      />
    </div>
  );
}
