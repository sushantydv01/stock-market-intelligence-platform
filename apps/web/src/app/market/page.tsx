"use client";

import React, { useMemo, useState } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { TimeSeriesLineChart } from "@/components/charts/TimeSeriesLineChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { fetchCorporateActions, fetchMarketHistory } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatCurrency,
  formatDateShort,
  formatInteger,
} from "@/lib/formatting/numbers";
import type { CorporateActionItem, OHLCVBar } from "@/types/api";

export default function MarketDataPage() {
  const { tickers, selectedTicker, setSelectedTicker, refreshWorkspace, refreshSeq } =
    useWorkspace();
  const [preset, setPreset] = useState<DateRangePreset>("ALL");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [showRawClose, setShowRawClose] = useState(true);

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

  const historyQuery = useApiQuery(
    (signal, bypass) =>
      fetchMarketHistory(
        selectedTicker,
        {
          startDate: effectiveRange.startDate,
          endDate: effectiveRange.endDate,
          limit: 5000,
          offset: 0,
        },
        { signal, bypassCache: bypass },
      ),
    [selectedTicker, effectiveRange.startDate, effectiveRange.endDate, refreshSeq],
  );

  const actionsQuery = useApiQuery(
    (signal, bypass) =>
      fetchCorporateActions(selectedTicker, effectiveRange, { signal, bypassCache: bypass }),
    [selectedTicker, effectiveRange.startDate, effectiveRange.endDate, refreshSeq],
  );

  const dividendCount = useMemo(
    () => (actionsQuery.data?.events ?? []).filter((e) => e.dividend_amount !== null).length,
    [actionsQuery.data],
  );
  const splitCount = useMemo(
    () => (actionsQuery.data?.events ?? []).filter((e) => e.stock_split_ratio !== null).length,
    [actionsQuery.data],
  );

  const chartData = useMemo(
    () =>
      (historyQuery.data?.records ?? []).map((bar) => ({
        date: bar.date,
        values: {
          adj_close: bar.adj_close,
          close: bar.close,
        },
      })),
    [historyQuery.data],
  );

  const chartSeries = useMemo(() => {
    const out = [{ key: "adj_close", label: "Adj. Close", color: "#12385b" }];
    if (showRawClose) {
      out.push({ key: "close", label: "Raw Close", color: "#64748b", dashed: true } as {
        key: string;
        label: string;
        color: string;
        dashed?: boolean;
      });
    }
    return out;
  }, [showRawClose]);

  const ohlcvColumns: ColumnDef<OHLCVBar>[] = [
    { key: "date", header: "Date", sortValue: (r) => r.date, render: (r) => <span className="font-mono">{r.date}</span> },
    { key: "open", header: "Open", align: "right", sortValue: (r) => r.open, render: (r) => formatCurrency(r.open) },
    { key: "high", header: "High", align: "right", sortValue: (r) => r.high, render: (r) => formatCurrency(r.high) },
    { key: "low", header: "Low", align: "right", sortValue: (r) => r.low, render: (r) => formatCurrency(r.low) },
    { key: "close", header: "Raw Close", align: "right", sortValue: (r) => r.close, render: (r) => formatCurrency(r.close) },
    { key: "adj_close", header: "Adj. Close", align: "right", sortValue: (r) => r.adj_close, render: (r) => <span className="font-semibold">{formatCurrency(r.adj_close)}</span> },
    { key: "volume", header: "Volume", align: "right", sortValue: (r) => r.volume, render: (r) => formatInteger(r.volume) },
  ];

  const actionColumns: ColumnDef<CorporateActionItem>[] = [
    {
      key: "effective_date",
      header: "Effective Date",
      sortValue: (r) => r.effective_date,
      render: (r) => <span className="font-mono">{r.effective_date}</span>,
    },
    {
      key: "dividend_amount",
      header: "Dividend ($/share)",
      align: "right",
      sortValue: (r) => r.dividend_amount,
      render: (r) => (r.dividend_amount !== null ? formatCurrency(r.dividend_amount, 4) : "—"),
    },
    {
      key: "stock_split_ratio",
      header: "Split Ratio",
      align: "right",
      sortValue: (r) => r.stock_split_ratio,
      render: (r) => (r.stock_split_ratio !== null ? `${r.stock_split_ratio}:1` : "—"),
    },
    {
      key: "source",
      header: "Source",
      render: (r) => <span className="font-mono text-[var(--text-secondary)]">{r.source}</span>,
    },
  ];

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
          historyQuery.refetch(true);
          actionsQuery.refetch(true);
        }}
      />

      <MetricStrip
        columns={4}
        items={[
          {
            label: "Selected Instrument",
            value: selectedTicker,
            sublabel: historyQuery.data
              ? `${formatDateShort(historyQuery.data.start_date)} to ${formatDateShort(historyQuery.data.end_date)}`
              : undefined,
          },
          {
            label: "Bars in Window",
            value: formatInteger(historyQuery.data?.total_rows),
            sublabel: "Curated daily OHLCV",
          },
          {
            label: "Dividend Events",
            value: formatInteger(dividendCount),
            sublabel: "In selected date range",
          },
          {
            label: "Stock Split Events",
            value: formatInteger(splitCount),
            sublabel: "Unadjusted raw vs adj_close split check",
          },
        ]}
      />

      <ChartFrame
        title={`${selectedTicker} Adjusted vs. Unadjusted Close History`}
        subtitle="Comparison highlights historical dividend & stock-split adjustments."
        rightSlot={
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={showRawClose}
              onChange={(e) => setShowRawClose(e.target.checked)}
            />
            Show unadjusted Close
          </label>
        }
      >
        {historyQuery.error ? (
          <ErrorPanel error={historyQuery.error} onRetry={() => historyQuery.refetch(true)} />
        ) : historyQuery.loading ? (
          <LoadingPanel label="Loading market price series..." heightClass="h-64" />
        ) : (
          <TimeSeriesLineChart
            data={chartData}
            series={chartSeries}
            valueFormatter={(v) => formatCurrency(v, 2)}
            ariaLabel={`${selectedTicker} adjusted vs raw close chart`}
          />
        )}
      </ChartFrame>

      <div className="space-y-4">
        <section className="space-y-2">
          <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">
            Daily OHLCV Price Table
          </h2>
          {historyQuery.error ? (
            <ErrorPanel error={historyQuery.error} />
          ) : historyQuery.loading ? (
            <LoadingPanel heightClass="h-48" />
          ) : (
            <DataTable
              rows={historyQuery.data?.records ?? []}
              columns={ohlcvColumns}
              rowKey={(r) => r.date}
              pageSize={15}
              initialSortKey="date"
              initialSortDir="desc"
            />
          )}
        </section>

        <section className="space-y-2">
          <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">
            Corporate Actions
          </h2>
          {actionsQuery.error ? (
            <ErrorPanel error={actionsQuery.error} />
          ) : actionsQuery.loading ? (
            <LoadingPanel heightClass="h-48" />
          ) : (
            <DataTable
              rows={actionsQuery.data?.events ?? []}
              columns={actionColumns}
              rowKey={(r, i) => `${r.effective_date}-${i}`}
              pageSize={15}
              initialSortKey="effective_date"
              initialSortDir="desc"
              emptyMessage={`No dividend or split events recorded for ${selectedTicker} in this date range.`}
            />
          )}
        </section>
      </div>
    </div>
  );
}
