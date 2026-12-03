"use client";

import React, { useMemo, useState } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { CorrelationHeatmap } from "@/components/charts/CorrelationHeatmap";
import { TimeSeriesLineChart } from "@/components/charts/TimeSeriesLineChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { useApiQuery } from "@/hooks/useApiQuery";
import { fetchCorrelation } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatDateShort,
  formatInteger,
  formatRatio,
} from "@/lib/formatting/numbers";

const PAIR_COLORS = ["#12385b", "#157347", "#9a5b13", "#64748b", "#b42318"];

export default function CorrelationAnalysisPage() {
  const { tickers, refreshWorkspace, refreshSeq } = useWorkspace();
  const availableTickers = useMemo(
    () => (tickers.length > 0 ? tickers.map((t) => t.ticker) : ["AAPL", "MSFT", "SPY"]),
    [tickers],
  );

  const [selectedList, setSelectedList] = useState<string[]>(["AAPL", "MSFT", "SPY"]);
  const [rollingWindow, setRollingWindow] = useState<number>(60);
  const [preset, setPreset] = useState<DateRangePreset>("3Y");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");

  const activeTickers = useMemo(() => {
    const valid = selectedList.filter((t) => availableTickers.includes(t));
    return valid.length >= 2 ? valid : availableTickers;
  }, [selectedList, availableTickers]);

  const anchorDate = tickers[0]?.latest_date;
  const effectiveRange = useMemo(() => {
    if (customStart || customEnd) {
      return { startDate: customStart || undefined, endDate: customEnd || undefined };
    }
    return computePresetDateRange(anchorDate, preset);
  }, [customStart, customEnd, anchorDate, preset]);

  const corrQuery = useApiQuery(
    (signal, bypass) =>
      fetchCorrelation(
        {
          tickers: activeTickers,
          startDate: effectiveRange.startDate,
          endDate: effectiveRange.endDate,
          rollingWindow,
        },
        { signal, bypassCache: bypass },
      ),
    [activeTickers.join(","), rollingWindow, effectiveRange.startDate, effectiveRange.endDate, refreshSeq],
    activeTickers.length >= 2,
  );

  const toggleTicker = (t: string) => {
    setSelectedList((prev) => {
      if (prev.includes(t)) {
        if (prev.length <= 2) return prev; // enforce >= 2 instruments
        return prev.filter((item) => item !== t);
      }
      return [...prev, t];
    });
  };

  const rollingPairs = useMemo(() => {
    const first = corrQuery.data?.rolling_series?.[0];
    if (!first) return [];
    return Object.keys(first.values).map((colKey, idx) => ({
      key: colKey,
      label: colKey.replace(/^corr_/, "").replace(/_\d+d$/, "").replace("_", " / "),
      color: PAIR_COLORS[idx % PAIR_COLORS.length] ?? "#12385b",
    }));
  }, [corrQuery.data]);

  const rollingChartData = useMemo(
    () =>
      (corrQuery.data?.rolling_series ?? []).map((pt) => ({
        date: pt.date,
        values: pt.values,
      })),
    [corrQuery.data],
  );

  return (
    <div className="space-y-4">
      <ControlBar
        showTicker={false}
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
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 text-xs">
              <span className="font-medium text-[var(--text-secondary)]">Universe</span>
              {availableTickers.map((t) => {
                const checked = activeTickers.includes(t);
                return (
                  <label
                    key={t}
                    className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2 py-0.5 font-mono text-xs ${
                      checked
                        ? "border-[var(--accent-navy)] bg-[var(--accent-navy-soft)] font-semibold text-[var(--accent-navy)]"
                        : "border-[var(--border-hairline)] text-[var(--text-secondary)]"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleTicker(t)}
                      className="sr-only"
                    />
                    {t}
                  </label>
                );
              })}
            </div>
            <label className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
              <span>Rolling Window</span>
              <select
                aria-label="Rolling correlation window"
                value={rollingWindow}
                onChange={(e) => setRollingWindow(Number(e.target.value))}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-xs text-[var(--text-primary)]"
              >
                <option value={20}>20d</option>
                <option value={60}>60d</option>
                <option value={120}>120d</option>
              </select>
            </label>
          </div>
        }
        onRefresh={() => {
          refreshWorkspace();
          corrQuery.refetch(true);
        }}
      />

      {corrQuery.error ? (
        <ErrorPanel error={corrQuery.error} onRetry={() => corrQuery.refetch(true)} />
      ) : corrQuery.loading && !corrQuery.data ? (
        <LoadingPanel label="Computing aligned daily return correlations..." heightClass="h-24" />
      ) : corrQuery.data ? (
        <MetricStrip
          columns={4}
          items={[
            { label: "Aligned Universe", value: corrQuery.data.tickers.join(" / "), sublabel: "Strict daily return basis" },
            { label: "Overlapping Return Days", value: formatInteger(corrQuery.data.aligned_observations), sublabel: `${formatDateShort(corrQuery.data.start_date)} to ${formatDateShort(corrQuery.data.end_date)}` },
            { label: "Pearson Methodology", value: "Linear Daily Returns", sublabel: "Never nominal prices" },
            { label: "Rolling Horizon", value: `${rollingWindow} Trading Days`, sublabel: `${rollingPairs.length} pairwise curves` },
          ]}
        />
      ) : null}

      {corrQuery.data ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ChartFrame
            title="Pearson Return Correlation Matrix"
            subtitle="Linear correlation on aligned daily Adjusted Close simple returns."
          >
            <CorrelationHeatmap
              tickers={corrQuery.data.tickers}
              matrix={corrQuery.data.pearson}
              methodLabel="Pearson r"
            />
          </ChartFrame>

          <ChartFrame
            title="Spearman Rank Correlation Matrix"
            subtitle="Monotonic rank correlation (robust to heavy-tail return outliers)."
          >
            <CorrelationHeatmap
              tickers={corrQuery.data.tickers}
              matrix={corrQuery.data.spearman}
              methodLabel="Spearman ρ"
            />
          </ChartFrame>
        </div>
      ) : null}

      <ChartFrame
        title={`Rolling ${rollingWindow}-Day Pairwise Return Correlations`}
        subtitle="Time-varying co-movement highlights correlation breakdown during stress regimes."
        rightSlot={
          <div className="flex flex-wrap items-center gap-3 text-[11px]">
            {rollingPairs.map((pair) => (
              <span key={pair.key} className="inline-flex items-center gap-1.5 font-mono">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: pair.color }} />
                {pair.label}
              </span>
            ))}
          </div>
        }
      >
        {corrQuery.error ? (
          <ErrorPanel error={corrQuery.error} />
        ) : corrQuery.loading ? (
          <LoadingPanel heightClass="h-60" />
        ) : (
          <TimeSeriesLineChart
            data={rollingChartData}
            series={rollingPairs}
            valueFormatter={(v) => formatRatio(v, 2)}
            zeroLine
            height={270}
            ariaLabel={`Rolling ${rollingWindow}-day pairwise return correlation chart`}
          />
        )}
      </ChartFrame>

      <NoticeStrip
        title="Statistical Basis"
        body={
          corrQuery.data?.note ??
          "Correlations are computed exclusively on aligned daily Adjusted Close returns. Three instruments represent a concentrated equity sample and are insufficient for broad diversification claims."
        }
      />
    </div>
  );
}
