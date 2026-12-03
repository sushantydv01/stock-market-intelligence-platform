"use client";

import React, { useMemo, useState } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { HorizontalComparisonChart } from "@/components/charts/HorizontalComparisonChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { fetchAnomalies, fetchAnomalySummary } from "@/lib/api/client";
import {
  formatCompactVolume,
  formatInteger,
  formatPercent,
  formatRatio,
  humanizeAnomalyType,
} from "@/lib/formatting/numbers";
import type { AnomalyEventItem } from "@/types/api";

const ANOMALY_TYPES = [
  { value: "", label: "All Categories" },
  { value: "return_outlier", label: "Return Outlier" },
  { value: "volatility_spike", label: "Volatility Spike" },
  { value: "volume_spike", label: "Volume Spike" },
  { value: "price_range_outlier", label: "Price Range Outlier" },
];

function formatAnomalyMetric(type: string, val: number): string {
  if (type === "volume_spike") return formatCompactVolume(val);
  return formatPercent(val, 2);
}

export default function AnomaliesPage() {
  const { tickers, refreshWorkspace, refreshSeq } = useWorkspace();
  const [tickerFilter, setTickerFilter] = useState<string>("");
  const [typeFilter, setTypeFilter] = useState<string>("");
  const [minSeverity, setMinSeverity] = useState<string>("3.5");
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");

  const summaryQuery = useApiQuery(
    (signal, bypass) => fetchAnomalySummary({ signal, bypassCache: bypass }),
    [refreshSeq],
  );

  const eventsQuery = useApiQuery(
    (signal, bypass) =>
      fetchAnomalies(
        {
          ticker: tickerFilter || undefined,
          anomalyType: typeFilter || undefined,
          minSeverity: minSeverity ? Number(minSeverity) : undefined,
          startDate: startDate || undefined,
          endDate: endDate || undefined,
          limit: 1000,
          offset: 0,
        },
        { signal, bypassCache: bypass },
      ),
    [tickerFilter, typeFilter, minSeverity, startDate, endDate, refreshSeq],
  );

  const categoryTotals = useMemo(() => {
    const totals: Record<string, number> = {};
    for (const t of summaryQuery.data?.tickers ?? []) {
      for (const [k, v] of Object.entries(t.counts_by_type)) {
        totals[k] = (totals[k] ?? 0) + v;
      }
    }
    return Object.entries(totals)
      .sort((a, b) => b[1] - a[1])
      .map(([cat, count]) => ({
        label: humanizeAnomalyType(cat),
        value: count,
        displayValue: formatInteger(count),
        color: cat === "return_outlier" ? "#b42318" : cat === "volatility_spike" ? "#9a5b13" : "#12385b",
      }));
  }, [summaryQuery.data]);

  const tickerTotals = useMemo(
    () =>
      (summaryQuery.data?.tickers ?? []).map((item) => ({
        label: item.ticker,
        value: item.total_anomalies,
        displayValue: formatInteger(item.total_anomalies),
        color: "#12385b",
      })),
    [summaryQuery.data],
  );

  const columns: ColumnDef<AnomalyEventItem>[] = [
    { key: "date", header: "Date", sortValue: (r) => r.date, render: (r) => <span className="font-mono">{r.date}</span> },
    { key: "ticker", header: "Ticker", sortValue: (r) => r.ticker, render: (r) => <span className="font-mono font-semibold">{r.ticker}</span> },
    {
      key: "anomaly_type",
      header: "Category",
      sortValue: (r) => r.anomaly_type,
      render: (r) => (
        <span className="rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--text-primary)]">
          {humanizeAnomalyType(r.anomaly_type)}
        </span>
      ),
    },
    {
      key: "severity_score",
      header: "MAD z-Score",
      align: "right",
      sortValue: (r) => r.severity_score,
      render: (r) => (
        <span
          className={`font-semibold ${
            r.severity_score >= 8 ? "text-[var(--negative)]" : "text-[var(--warning)]"
          }`}
        >
          {formatRatio(r.severity_score, 2)}
        </span>
      ),
    },
    {
      key: "observed_metric",
      header: "Observed",
      align: "right",
      sortValue: (r) => r.observed_metric,
      render: (r) => formatAnomalyMetric(r.anomaly_type, r.observed_metric),
    },
    {
      key: "historical_comparison",
      header: "Prior 60d Median",
      align: "right",
      sortValue: (r) => r.historical_comparison,
      render: (r) => formatAnomalyMetric(r.anomaly_type, r.historical_comparison),
    },
    {
      key: "explanation",
      header: "Causal Diagnostic",
      render: (r) => <span className="text-[var(--text-secondary)]">{r.explanation}</span>,
    },
  ];

  const tickerNames = tickers.length > 0 ? tickers.map((t) => t.ticker) : ["AAPL", "MSFT", "SPY"];

  return (
    <div className="space-y-4">
      <ControlBar
        showTicker={false}
        showDateRange
        startDate={startDate}
        endDate={endDate}
        onStartDateChange={setStartDate}
        onEndDateChange={setEndDate}
        extraControls={
          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
              <span>Ticker</span>
              <select
                aria-label="Filter anomalies by ticker"
                value={tickerFilter}
                onChange={(e) => setTickerFilter(e.target.value)}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-xs text-[var(--text-primary)]"
              >
                <option value="">All</option>
                {tickerNames.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
              <span>Category</span>
              <select
                aria-label="Filter anomalies by category"
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
              >
                {ANOMALY_TYPES.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
              <span>Min MAD z</span>
              <select
                aria-label="Minimum anomaly severity"
                value={minSeverity}
                onChange={(e) => setMinSeverity(e.target.value)}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-xs text-[var(--text-primary)]"
              >
                <option value="3.5">&ge; 3.5</option>
                <option value="4.0">&ge; 4.0</option>
                <option value="5.0">&ge; 5.0</option>
                <option value="8.0">&ge; 8.0</option>
                <option value="10.0">&ge; 10.0</option>
              </select>
            </label>

            {tickerFilter || typeFilter || startDate || endDate || minSeverity !== "3.5" ? (
              <button
                type="button"
                onClick={() => {
                  setTickerFilter("");
                  setTypeFilter("");
                  setMinSeverity("3.5");
                  setStartDate("");
                  setEndDate("");
                }}
                className="rounded border border-[var(--border-hairline)] px-2 py-1 text-[11px] text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
              >
                Reset Filters
              </button>
            ) : null}
          </div>
        }
        onRefresh={() => {
          refreshWorkspace();
          summaryQuery.refetch(true);
          eventsQuery.refetch(true);
        }}
      />

      {summaryQuery.error ? (
        <ErrorPanel error={summaryQuery.error} />
      ) : summaryQuery.data ? (
        <>
          <MetricStrip
            columns={4}
            items={[
              { label: "Universe Total Anomalies", value: formatInteger(summaryQuery.data.total_anomalies), sublabel: "Strictly causal 60d MAD baseline" },
              { label: "Filtered Matching Events", value: formatInteger(eventsQuery.data?.total_count), sublabel: `Loaded ${formatInteger(eventsQuery.data?.events.length)} rows` },
              { label: "Baseline Window", value: "60 Trading Days", sublabel: "Threshold: |MAD z| >= 3.5" },
              { label: "Categories Monitored", value: String(categoryTotals.length), sublabel: "Return, Vol, Volume, Intraday Range" },
            ]}
          />

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <ChartFrame title="Anomalies by Statistical Category" subtitle="Counts across full curated history">
              <HorizontalComparisonChart items={categoryTotals} />
            </ChartFrame>
            <ChartFrame title="Anomalies by Instrument" subtitle="Flagged events per tracked ticker">
              <HorizontalComparisonChart items={tickerTotals} />
            </ChartFrame>
          </div>
        </>
      ) : null}

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-[13px] font-semibold">Anomaly Event Log</h2>
          <span className="text-[11px] text-[var(--text-secondary)]">
            Ordered newest first; click column headers to re-sort
          </span>
        </div>
        {eventsQuery.error ? (
          <ErrorPanel error={eventsQuery.error} onRetry={() => eventsQuery.refetch(true)} />
        ) : eventsQuery.loading ? (
          <LoadingPanel label="Querying causal anomaly records..." heightClass="h-48" />
        ) : (
          <DataTable
            rows={eventsQuery.data?.events ?? []}
            columns={columns}
            rowKey={(r, i) => `${r.date}-${r.ticker}-${r.anomaly_type}-${i}`}
            pageSize={15}
            initialSortKey="date"
            initialSortDir="desc"
          />
        )}
      </section>

      <NoticeStrip
        title="Statistical Caveat"
        body={
          eventsQuery.data?.disclaimer ??
          "Descriptive statistical outliers detected against trailing 60-day robust MAD baselines. Anomalies do not imply fraud, market manipulation, guaranteed crashes, or trading signals."
        }
      />
    </div>
  );
}
