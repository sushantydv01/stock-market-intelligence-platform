"use client";

import React, { useMemo, useState } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { DrawdownAreaChart } from "@/components/charts/DrawdownAreaChart";
import { TimeSeriesLineChart } from "@/components/charts/TimeSeriesLineChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { useApiQuery } from "@/hooks/useApiQuery";
import { fetchBenchmark, fetchDrawdown, fetchPerformance } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatDateShort,
  formatInteger,
  formatPercent,
  formatRatio,
  valueToneClass,
} from "@/lib/formatting/numbers";

export default function PerformanceAnalyticsPage() {
  const { tickers, selectedTicker, setSelectedTicker, refreshWorkspace, refreshSeq } =
    useWorkspace();
  const [preset, setPreset] = useState<DateRangePreset>("ALL");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [benchmarkTicker, setBenchmarkTicker] = useState("SPY");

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

  const perfQuery = useApiQuery(
    (signal, bypass) =>
      fetchPerformance(selectedTicker, effectiveRange, { signal, bypassCache: bypass }),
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

  const benchQuery = useApiQuery(
    (signal, bypass) =>
      fetchBenchmark(
        selectedTicker,
        { ...effectiveRange, benchmark: benchmarkTicker },
        { signal, bypassCache: bypass },
      ),
    [selectedTicker, benchmarkTicker, effectiveRange.startDate, effectiveRange.endDate, refreshSeq],
  );

  const wealthChartData = useMemo(
    () =>
      (ddQuery.data?.series ?? []).map((pt) => ({
        date: pt.date,
        values: { wealth: pt.wealth_index * 100 },
      })),
    [ddQuery.data],
  );

  const tickerNames = tickers.length > 0 ? tickers.map((t) => t.ticker) : ["AAPL", "MSFT", "SPY"];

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
        extraControls={
          <label className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
            <span>Benchmark</span>
            <select
              aria-label="Select benchmark ticker"
              value={benchmarkTicker}
              onChange={(e) => setBenchmarkTicker(e.target.value)}
              className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-xs text-[var(--text-primary)]"
            >
              {tickerNames.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
        }
        onRefresh={() => {
          refreshWorkspace();
          perfQuery.refetch(true);
          ddQuery.refetch(true);
          benchQuery.refetch(true);
        }}
      />

      {perfQuery.error ? (
        <ErrorPanel error={perfQuery.error} onRetry={() => perfQuery.refetch(true)} />
      ) : perfQuery.loading && !perfQuery.data ? (
        <LoadingPanel label={`Computing performance metrics for ${selectedTicker}...`} heightClass="h-28" />
      ) : perfQuery.data ? (
        <MetricStrip
          columns={6}
          items={[
            {
              label: "Cumulative Total Return",
              value: formatPercent(perfQuery.data.cumulative_total_return, 2, true),
              sublabel: `${formatDateShort(perfQuery.data.start_date)} to ${formatDateShort(perfQuery.data.end_date)}`,
              tone: (perfQuery.data.cumulative_total_return ?? 0) >= 0 ? "positive" : "negative",
            },
            {
              label: "CAGR (Geometric)",
              value: formatPercent(perfQuery.data.cagr, 2, true),
              sublabel: `Arith: ${formatPercent(perfQuery.data.annualized_arithmetic_return, 2, true)}`,
              tone: (perfQuery.data.cagr ?? 0) >= 0 ? "positive" : "negative",
            },
            {
              label: "YTD Return",
              value: formatPercent(perfQuery.data.ytd_return, 2, true),
              tone: (perfQuery.data.ytd_return ?? 0) >= 0 ? "positive" : "negative",
            },
            {
              label: "Annualized Volatility",
              value: formatPercent(perfQuery.data.annualized_volatility, 2),
              sublabel: `${formatInteger(perfQuery.data.return_observations)} return sessions`,
            },
            {
              label: "Max Drawdown",
              value: formatPercent(ddQuery.data?.max_drawdown, 2),
              sublabel: ddQuery.data?.max_drawdown_date ?? undefined,
              tone: "negative",
            },
            {
              label: "Positive Trading Days",
              value: formatPercent(perfQuery.data.positive_day_pct, 1),
              sublabel: `Gain/Loss: ${formatRatio(perfQuery.data.gain_loss_ratio, 2)}x`,
            },
          ]}
        />
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <ChartFrame
          title={`${selectedTicker} Cumulative Growth Index ($100 Base)`}
          subtitle="Compounded Adjusted Close total-return index over selected period."
        >
          {ddQuery.error ? (
            <ErrorPanel error={ddQuery.error} />
          ) : ddQuery.loading ? (
            <LoadingPanel heightClass="h-60" />
          ) : (
            <TimeSeriesLineChart
              data={wealthChartData}
              series={[{ key: "wealth", label: "Growth ($100 Base)", color: "#12385b" }]}
              valueFormatter={(v) => `$${v.toFixed(0)}`}
              height={240}
              ariaLabel={`${selectedTicker} cumulative wealth index chart`}
            />
          )}
        </ChartFrame>

        <ChartFrame
          title={`${selectedTicker} Underwater Drawdown Curve`}
          subtitle="Percentage decline from prior Adjusted Close high-water mark."
        >
          {ddQuery.error ? (
            <ErrorPanel error={ddQuery.error} />
          ) : ddQuery.loading ? (
            <LoadingPanel heightClass="h-60" />
          ) : (
            <DrawdownAreaChart series={ddQuery.data?.series ?? []} height={240} />
          )}
        </ChartFrame>
      </div>

      {perfQuery.data ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <div className="border-b border-[var(--border-hairline)] px-4 py-2.5">
              <h2 className="text-[13px] font-semibold">Return Horizons & Daily Distribution</h2>
            </div>
            <div className="divide-y divide-[var(--border-hairline)] text-xs">
              {[
                { label: "Trailing 1-Month Return (21d)", value: formatPercent(perfQuery.data.period_returns["1m"], 2, true), raw: perfQuery.data.period_returns["1m"] },
                { label: "Trailing 3-Month Return (63d)", value: formatPercent(perfQuery.data.period_returns["3m"], 2, true), raw: perfQuery.data.period_returns["3m"] },
                { label: "Trailing 6-Month Return (126d)", value: formatPercent(perfQuery.data.period_returns["6m"], 2, true), raw: perfQuery.data.period_returns["6m"] },
                { label: "Trailing 12-Month Return (252d)", value: formatPercent(perfQuery.data.period_returns["12m"], 2, true), raw: perfQuery.data.period_returns["12m"] },
                { label: `Best Trading Day (${perfQuery.data.best_day_date ?? "—"})`, value: formatPercent(perfQuery.data.best_day_return, 2, true), raw: perfQuery.data.best_day_return },
                { label: `Worst Trading Day (${perfQuery.data.worst_day_date ?? "—"})`, value: formatPercent(perfQuery.data.worst_day_return, 2, true), raw: perfQuery.data.worst_day_return },
                { label: "Average Up Day vs. Down Day", value: `${formatPercent(perfQuery.data.average_gain, 2, true)} / ${formatPercent(perfQuery.data.average_loss, 2, true)}` },
                { label: "Mean / Median Daily Return", value: `${formatPercent(perfQuery.data.mean_daily_return, 3, true)} / ${formatPercent(perfQuery.data.median_daily_return, 3, true)}` },
              ].map((row) => (
                <div key={row.label} className="flex items-center justify-between px-4 py-2">
                  <span className="text-[var(--text-secondary)]">{row.label}</span>
                  <span className={`font-mono font-semibold tabular-nums ${valueToneClass(row.raw)}`}>
                    {row.value}
                  </span>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <div className="border-b border-[var(--border-hairline)] px-4 py-2.5">
              <h2 className="text-[13px] font-semibold">
                Benchmark-Relative Metrics ({selectedTicker} vs {benchmarkTicker})
              </h2>
            </div>
            {benchQuery.error ? (
              <div className="p-4">
                <ErrorPanel error={benchQuery.error} />
              </div>
            ) : benchQuery.loading ? (
              <div className="p-4">
                <LoadingPanel heightClass="h-44" />
              </div>
            ) : benchQuery.data ? (
              <div className="divide-y divide-[var(--border-hairline)] text-xs">
                {[
                  { label: "Aligned Trading Observations", value: formatInteger(benchQuery.data.aligned_observations) },
                  { label: "CAPM Beta (Excess over RF)", value: formatRatio(benchQuery.data.beta, 3) },
                  { label: "Jensen's Alpha (Annualized)", value: formatPercent(benchQuery.data.jensens_alpha, 2, true), raw: benchQuery.data.jensens_alpha },
                  { label: "Return Correlation vs. Benchmark", value: formatRatio(benchQuery.data.correlation, 3) },
                  { label: "Annualized Tracking Error", value: formatPercent(benchQuery.data.tracking_error, 2) },
                  { label: "Information Ratio", value: formatRatio(benchQuery.data.information_ratio, 3) },
                  { label: "Relative Cumulative Return", value: formatPercent(benchQuery.data.relative_cumulative_return, 2, true), raw: benchQuery.data.relative_cumulative_return },
                  { label: "Upside / Downside Beta", value: `${formatRatio(benchQuery.data.upside_beta, 2)} / ${formatRatio(benchQuery.data.downside_beta, 2)}` },
                ].map((row) => (
                  <div key={row.label} className="flex items-center justify-between px-4 py-2">
                    <span className="text-[var(--text-secondary)]">{row.label}</span>
                    <span className={`font-mono font-semibold tabular-nums ${valueToneClass(row.raw)}`}>
                      {row.value}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}
          </section>
        </div>
      ) : null}

      <NoticeStrip
        title="Methodology"
        body="All return figures use Adjusted Close prices. Geometric CAGR and Arithmetic Annualized Return are reported separately because compounding over volatile periods creates variance drag. Benchmark CAPM alpha and beta use backward-aligned FRED DGS3MO yields."
      />
    </div>
  );
}
