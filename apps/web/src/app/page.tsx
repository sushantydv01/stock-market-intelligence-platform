"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { TimeSeriesLineChart } from "@/components/charts/TimeSeriesLineChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { fetchMarketHistory, fetchMarketOverview } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatCompactVolume,
  formatCurrency,
  formatDateShort,
  formatInteger,
  formatPercent,
  formatSignedCurrencyChange,
  formatTimestampUTC,
  signedMarker,
  valueToneClass,
} from "@/lib/formatting/numbers";
import type { MarketOverviewItem, OHLCVBar } from "@/types/api";

export default function MarketOverviewPage() {
  const {
    tickers,
    selectedTicker,
    setSelectedTicker,
    readiness,
    refreshWorkspace,
    refreshSeq,
  } = useWorkspace();

  const [preset, setPreset] = useState<DateRangePreset>("1Y");
  const [customStart, setCustomStart] = useState<string>("");
  const [customEnd, setCustomEnd] = useState<string>("");
  const [showRawClose, setShowRawClose] = useState<boolean>(false);

  const overviewQuery = useApiQuery(
    (signal, bypass) => fetchMarketOverview({ signal, bypassCache: bypass }),
    [refreshSeq],
  );

  const activeAnchorDate = useMemo(() => {
    const match = overviewQuery.data?.instruments.find((i) => i.ticker === selectedTicker);
    return match?.latest_date ?? overviewQuery.data?.as_of_date ?? undefined;
  }, [overviewQuery.data, selectedTicker]);

  const effectiveRange = useMemo(() => {
    if (customStart || customEnd) {
      return {
        startDate: customStart || undefined,
        endDate: customEnd || undefined,
      };
    }
    return computePresetDateRange(activeAnchorDate, preset);
  }, [customStart, customEnd, activeAnchorDate, preset]);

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

  const selectedOverview = useMemo(
    () => overviewQuery.data?.instruments.find((i) => i.ticker === selectedTicker) ?? null,
    [overviewQuery.data, selectedTicker],
  );

  const chartSeries = useMemo(() => {
    const base = [
      { key: "adj_close", label: "Adj. Close", color: "#12385b" },
    ];
    if (showRawClose) {
      base.push({ key: "close", label: "Raw Close", color: "#64748b", dashed: true } as {
        key: string;
        label: string;
        color: string;
        dashed?: boolean;
      });
    }
    return base;
  }, [showRawClose]);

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

  const watchlistColumns: ColumnDef<MarketOverviewItem>[] = [
    {
      key: "ticker",
      header: "Ticker",
      sortValue: (r) => r.ticker,
      render: (r) => (
        <span className="inline-flex items-center gap-2 font-mono font-semibold text-[var(--accent-navy)]">
          <span>{r.ticker}</span>
          {r.ticker === selectedTicker ? (
            <span className="rounded bg-[var(--accent-navy-soft)] px-1.5 py-0.5 text-[10px] font-medium">
              Selected
            </span>
          ) : null}
        </span>
      ),
    },
    {
      key: "latest_adj_close",
      header: "Adj. Close",
      align: "right",
      sortValue: (r) => r.latest_adj_close,
      render: (r) => formatCurrency(r.latest_adj_close),
    },
    {
      key: "latest_raw_close",
      header: "Raw Close",
      align: "right",
      sortValue: (r) => r.latest_raw_close,
      render: (r) => formatCurrency(r.latest_raw_close),
    },
    {
      key: "daily_adj_close_change",
      header: "1D Change (Adj.)",
      align: "right",
      sortValue: (r) => r.daily_adj_close_change,
      render: (r) => (
        <span className={valueToneClass(r.daily_adj_close_change)}>
          {formatSignedCurrencyChange(r.daily_adj_close_change)}
        </span>
      ),
    },
    {
      key: "daily_adj_close_pct_change",
      header: "1D Return (Adj.)",
      align: "right",
      sortValue: (r) => r.daily_adj_close_pct_change,
      render: (r) => (
        <span className={valueToneClass(r.daily_adj_close_pct_change)}>
          {signedMarker(r.daily_adj_close_pct_change)}{" "}
          {formatPercent(r.daily_adj_close_pct_change, 2, true)}
        </span>
      ),
    },
    {
      key: "volume",
      header: "Latest Volume",
      align: "right",
      sortValue: (r) => r.volume,
      render: (r) => formatCompactVolume(r.volume),
    },
    {
      key: "coverage",
      header: "Coverage Window",
      sortValue: (r) => r.trading_days,
      render: (r) => (
        <span className="font-mono text-[11px] text-[var(--text-secondary)]">
          {r.coverage_start_date} to {r.coverage_end_date} ({formatInteger(r.trading_days)}d)
        </span>
      ),
    },
    {
      key: "actions",
      header: "Drilldown",
      render: (r) => (
        <Link
          href="/performance"
          onClick={(e) => {
            e.stopPropagation();
            setSelectedTicker(r.ticker);
          }}
          className="text-xs font-medium text-[var(--accent-navy)] hover:underline"
        >
          Analytics
        </Link>
      ),
    },
  ];

  const ohlcvColumns: ColumnDef<OHLCVBar>[] = [
    {
      key: "date",
      header: "Date",
      sortValue: (r) => r.date,
      render: (r) => <span className="font-mono">{r.date}</span>,
    },
    {
      key: "open",
      header: "Open",
      align: "right",
      sortValue: (r) => r.open,
      render: (r) => formatCurrency(r.open),
    },
    {
      key: "high",
      header: "High",
      align: "right",
      sortValue: (r) => r.high,
      render: (r) => formatCurrency(r.high),
    },
    {
      key: "low",
      header: "Low",
      align: "right",
      sortValue: (r) => r.low,
      render: (r) => formatCurrency(r.low),
    },
    {
      key: "close",
      header: "Close (Raw)",
      align: "right",
      sortValue: (r) => r.close,
      render: (r) => formatCurrency(r.close),
    },
    {
      key: "adj_close",
      header: "Adj. Close",
      align: "right",
      sortValue: (r) => r.adj_close,
      render: (r) => <span className="font-semibold">{formatCurrency(r.adj_close)}</span>,
    },
    {
      key: "volume",
      header: "Volume",
      align: "right",
      sortValue: (r) => r.volume,
      render: (r) => formatInteger(r.volume),
    },
  ];

  return (
    <div className="space-y-4">
      <ControlBar
        tickers={tickers}
        selectedTicker={selectedTicker}
        onSelectTicker={setSelectedTicker}
        preset={preset}
        onSelectPreset={(next) => {
          setCustomStart("");
          setCustomEnd("");
          setPreset(next);
        }}
        startDate={customStart || (effectiveRange.startDate ?? "")}
        endDate={customEnd || (effectiveRange.endDate ?? "")}
        onStartDateChange={setCustomStart}
        onEndDateChange={setCustomEnd}
        onRefresh={() => {
          refreshWorkspace();
          overviewQuery.refetch(true);
          historyQuery.refetch(true);
        }}
      />

      {overviewQuery.error ? (
        <ErrorPanel error={overviewQuery.error} onRetry={() => overviewQuery.refetch(true)} />
      ) : overviewQuery.loading && !overviewQuery.data ? (
        <LoadingPanel label="Loading tracked market universe..." heightClass="h-24" />
      ) : overviewQuery.data ? (
        <MetricStrip
          columns={4}
          items={[
            {
              label: "Tracked Instruments",
              value: String(overviewQuery.data.count),
              sublabel: overviewQuery.data.instruments.map((i) => i.ticker).join(", "),
            },
            {
              label: "Latest Market Date",
              value: formatDateShort(overviewQuery.data.as_of_date),
              sublabel: readiness ? `Checked ${formatTimestampUTC(readiness.timestamp)}` : undefined,
            },
            {
              label: `${selectedTicker} Latest Adj. Close`,
              value: formatCurrency(selectedOverview?.latest_adj_close),
              sublabel: selectedOverview
                ? `Raw Close: ${formatCurrency(selectedOverview.latest_raw_close)}`
                : undefined,
            },
            {
              label: `${selectedTicker} 1D Return (Adj.)`,
              value: `${signedMarker(selectedOverview?.daily_adj_close_pct_change)} ${formatPercent(selectedOverview?.daily_adj_close_pct_change, 2, true)}`.trim(),
              sublabel: selectedOverview
                ? `${formatSignedCurrencyChange(selectedOverview.daily_adj_close_change)} · Vol ${formatCompactVolume(selectedOverview.volume)}`
                : undefined,
              tone:
                (selectedOverview?.daily_adj_close_pct_change ?? 0) > 0
                  ? "positive"
                  : (selectedOverview?.daily_adj_close_pct_change ?? 0) < 0
                    ? "negative"
                    : "neutral",
            },
          ]}
        />
      ) : null}

      {overviewQuery.data ? (
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">
              Curated Market Universe Watchlist
            </h2>
            <span className="text-[11px] text-[var(--text-secondary)]">
              Click a row to load its historical series or open Analytics
            </span>
          </div>
          <DataTable
            rows={overviewQuery.data.instruments}
            columns={watchlistColumns}
            rowKey={(r) => r.ticker}
            initialSortKey="ticker"
            initialSortDir="asc"
            onRowClick={(row) => setSelectedTicker(row.ticker)}
          />
        </section>
      ) : null}

      <ChartFrame
        title={`${selectedTicker} Historical Price Series`}
        subtitle={`Basis: Adjusted Close${showRawClose ? " & Unadjusted Raw Close" : ""} · ${
          historyQuery.data
            ? `${formatInteger(historyQuery.data.records.length)} trading sessions (${formatDateShort(historyQuery.data.start_date)} to ${formatDateShort(historyQuery.data.end_date)})`
            : "Loading range..."
        }`}
        rightSlot={
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={showRawClose}
              onChange={(e) => setShowRawClose(e.target.checked)}
              className="rounded border-[var(--border-strong)]"
            />
            Compare unadjusted raw close
          </label>
        }
        footer="Adjusted Close incorporates historical dividends and stock splits and is used across all return, risk, and correlation calculations."
      >
        {historyQuery.error ? (
          <ErrorPanel error={historyQuery.error} onRetry={() => historyQuery.refetch(true)} />
        ) : historyQuery.loading ? (
          <LoadingPanel label={`Loading ${selectedTicker} price history...`} heightClass="h-64" />
        ) : (
          <TimeSeriesLineChart
            data={chartData}
            series={chartSeries}
            valueFormatter={(v) => formatCurrency(v, 2)}
            ariaLabel={`${selectedTicker} historical adjusted close price chart`}
          />
        )}
      </ChartFrame>

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">
            {selectedTicker} Historical OHLCV Bars
          </h2>
          <Link href="/market" className="text-xs font-medium text-[var(--accent-navy)] hover:underline">
            View corporate actions & full table
          </Link>
        </div>
        {historyQuery.data ? (
          <DataTable
            rows={historyQuery.data.records}
            columns={ohlcvColumns}
            rowKey={(r) => r.date}
            pageSize={12}
            initialSortKey="date"
            initialSortDir="desc"
          />
        ) : null}
      </section>

      <NoticeStrip
        title="Scope"
        body="Curated market data from local DuckDB/Parquet storage. Values shown reflect latest verified ingestion snapshots; no synthetic interpolation or forward projections."
      />
    </div>
  );
}
