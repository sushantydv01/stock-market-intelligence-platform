"use client";

import React, { useMemo, useState } from "react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { RegimeTimelineChart } from "@/components/charts/RegimeTimelineChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import { fetchRegimeHistory, fetchRegimeSummary } from "@/lib/api/client";
import {
  computePresetDateRange,
  type DateRangePreset,
  formatInteger,
  formatPercent,
  formatRatio,
  valueToneClass,
} from "@/lib/formatting/numbers";
import type { RegimeStatsItem } from "@/types/api";

const REGIME_ORDER = ["Low Volatility", "Normal Volatility", "High Volatility"];

export default function VolatilityRegimesPage() {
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

  const historyQuery = useApiQuery(
    (signal, bypass) =>
      fetchRegimeHistory(
        selectedTicker,
        { ...effectiveRange, limit: 5000, offset: 0 },
        { signal, bypassCache: bypass },
      ),
    [selectedTicker, effectiveRange.startDate, effectiveRange.endDate, refreshSeq],
  );

  const summaryQuery = useApiQuery(
    (signal, bypass) => fetchRegimeSummary(selectedTicker, { signal, bypassCache: bypass }),
    [selectedTicker, refreshSeq],
  );

  const latestObservation = useMemo(() => {
    const recs = historyQuery.data?.records ?? [];
    for (let i = recs.length - 1; i >= 0; i--) {
      if (recs[i]?.regime) return recs[i];
    }
    return recs[recs.length - 1] ?? null;
  }, [historyQuery.data]);

  const statsColumns: ColumnDef<RegimeStatsItem>[] = [
    {
      key: "regime",
      header: "Regime",
      render: (r) => <span className="font-semibold text-[var(--text-primary)]">{r.regime}</span>,
    },
    { key: "days", header: "Days", align: "right", sortValue: (r) => r.days, render: (r) => formatInteger(r.days) },
    { key: "pct_of_sample", header: "Sample Share", align: "right", sortValue: (r) => r.pct_of_sample, render: (r) => formatPercent(r.pct_of_sample, 1) },
    {
      key: "annualized_return_approx",
      header: "Realized Ann. Return (Approx.)",
      align: "right",
      sortValue: (r) => r.annualized_return_approx,
      render: (r) => <span className={valueToneClass(r.annualized_return_approx)}>{formatPercent(r.annualized_return_approx, 1, true)}</span>,
    },
    { key: "realized_annualized_vol", header: "Realized Ann. Vol", align: "right", sortValue: (r) => r.realized_annualized_vol, render: (r) => formatPercent(r.realized_annualized_vol, 1) },
    { key: "avg_spell_days", header: "Avg Spell", align: "right", sortValue: (r) => r.avg_spell_days, render: (r) => `${formatRatio(r.avg_spell_days, 1)}d` },
    { key: "max_spell_days", header: "Max Spell", align: "right", sortValue: (r) => r.max_spell_days, render: (r) => `${r.max_spell_days}d` },
    { key: "self_transition_prob", header: "Persistence P(i→i)", align: "right", sortValue: (r) => r.self_transition_prob, render: (r) => formatPercent(r.self_transition_prob, 1) },
  ];

  const sum = summaryQuery.data;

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
          summaryQuery.refetch(true);
        }}
      />

      {historyQuery.error ? (
        <ErrorPanel error={historyQuery.error} />
      ) : historyQuery.loading && !historyQuery.data ? (
        <LoadingPanel label={`Classifying volatility regimes for ${selectedTicker}...`} heightClass="h-24" />
      ) : (
        <MetricStrip
          columns={4}
          items={[
            {
              label: "Latest Observed Regime",
              value: latestObservation?.regime ?? "—",
              sublabel: latestObservation ? `As of ${latestObservation.date} (${latestObservation.split})` : undefined,
              tone:
                latestObservation?.regime === "High Volatility"
                  ? "negative"
                  : latestObservation?.regime === "Low Volatility"
                    ? "positive"
                    : "neutral",
            },
            {
              label: "Latest 20d Annualized Vol",
              value: formatPercent(latestObservation?.vol_20d, 2),
              sublabel: `1D Return: ${formatPercent(latestObservation?.ret_1d, 2, true)}`,
            },
            {
              label: "Low / Normal Cutoff (33rd Pct)",
              value: formatPercent(sum?.low_vol_threshold ?? historyQuery.data?.low_vol_threshold, 2),
              sublabel: "Calibrated on initial 80% dev split",
            },
            {
              label: "Normal / High Cutoff (67th Pct)",
              value: formatPercent(sum?.high_vol_threshold ?? historyQuery.data?.high_vol_threshold, 2),
              sublabel: `${formatInteger(historyQuery.data?.total_rows)} trading days classified`,
            },
          ]}
        />
      )}

      <ChartFrame
        title={`${selectedTicker} Trailing 20-Day Volatility & Regime History`}
        subtitle="Shaded bands highlight Low (green), Normal (slate), and High (red) volatility tertiles."
        rightSlot={
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[rgba(21,115,71,0.28)]" />
              Low Vol
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[rgba(100,116,139,0.25)]" />
              Normal Vol
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[rgba(180,35,24,0.28)]" />
              High Vol
            </span>
          </div>
        }
      >
        {historyQuery.error ? (
          <ErrorPanel error={historyQuery.error} />
        ) : historyQuery.loading ? (
          <LoadingPanel heightClass="h-64" />
        ) : historyQuery.data ? (
          <RegimeTimelineChart
            records={historyQuery.data.records}
            lowThreshold={historyQuery.data.low_vol_threshold}
            highThreshold={historyQuery.data.high_vol_threshold}
          />
        ) : null}
      </ChartFrame>

      {sum ? (
        <div className="space-y-4">
          <section className="space-y-2">
            <h2 className="text-[13px] font-semibold">
              Full-Sample Regime Duration & Volatility Stats
            </h2>
            <DataTable rows={sum.regimes} columns={statsColumns} rowKey={(r) => r.regime} />
          </section>

          <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <div className="border-b border-[var(--border-hairline)] px-4 py-2.5">
              <h2 className="text-[13px] font-semibold">Empirical Transition Probabilities</h2>
              <p className="text-[11px] text-[var(--text-secondary)]">
                Row: Day t regime · Column: Day t+1 regime
              </p>
            </div>
            <div className="table-scroll overflow-x-auto p-3">
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-hairline)] text-[11px] text-[var(--text-secondary)]">
                    <th className="px-2 py-1.5 text-left font-medium">From \ To</th>
                    {REGIME_ORDER.map((lbl) => (
                      <th key={lbl} className="px-2 py-1.5 text-right font-medium">
                        {lbl.replace(" Volatility", "")}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  {REGIME_ORDER.map((fromLbl) => (
                    <tr key={fromLbl}>
                      <td className="px-2 py-2 font-medium text-[var(--text-primary)]">
                        {fromLbl.replace(" Volatility", "")}
                      </td>
                      {REGIME_ORDER.map((toLbl) => {
                        const prob = sum.transition_matrix[fromLbl]?.[toLbl];
                        return (
                          <td
                            key={toLbl}
                            className={`px-2 py-2 text-right font-mono tabular-nums ${
                              fromLbl === toLbl ? "font-semibold text-[var(--accent-navy)]" : ""
                            }`}
                          >
                            {formatPercent(prob, 1)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      ) : null}

      <NoticeStrip
        title="Descriptive Regime Caveat"
        body={
          sum?.disclaimer ??
          historyQuery.data?.disclaimer ??
          "Descriptive historical volatility regimes classified against training-split tertile cutoffs. They summarize realized dispersion and do not predict future regime shifts or market direction."
        }
      />
    </div>
  );
}
