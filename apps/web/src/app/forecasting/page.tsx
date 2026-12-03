"use client";

import React from "react";
import { AlertCircle } from "lucide-react";
import { ChartFrame } from "@/components/charts/ChartFrame";
import { HorizontalComparisonChart } from "@/components/charts/HorizontalComparisonChart";
import { ControlBar } from "@/components/filters/ControlBar";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { MetricStrip } from "@/components/metrics/MetricGrid";
import { ErrorPanel, LoadingPanel, NoticeStrip } from "@/components/states/StateBanner";
import { DataTable, type ColumnDef } from "@/components/tables/DataTable";
import { useApiQuery } from "@/hooks/useApiQuery";
import {
  fetchForecastComparison,
  fetchForecastEvaluation,
  fetchLatestForecast,
} from "@/lib/api/client";
import {
  formatInteger,
  formatPercent,
  formatRatio,
  humanizeModelName,
  valueToneClass,
} from "@/lib/formatting/numbers";
import type { BaselineComparisonItem, ForecastEvaluationMetricItem } from "@/types/api";

export default function ForecastResearchPage() {
  const { tickers, selectedTicker, setSelectedTicker, refreshWorkspace, refreshSeq } =
    useWorkspace();

  const latestQuery = useApiQuery(
    (signal, bypass) =>
      fetchLatestForecast(selectedTicker, { signal, bypassCache: bypass }),
    [selectedTicker, refreshSeq],
  );

  const evalQuery = useApiQuery(
    (signal, bypass) =>
      fetchForecastEvaluation(selectedTicker, { signal, bypassCache: bypass }),
    [selectedTicker, refreshSeq],
  );

  const compQuery = useApiQuery(
    (signal, bypass) =>
      fetchForecastComparison(undefined, { signal, bypassCache: bypass }),
    [refreshSeq],
  );

  const baselineCols: ColumnDef<BaselineComparisonItem>[] = [
    {
      key: "model",
      header: "Model / Baseline",
      sortValue: (r) => r.model,
      render: (r) => <span className="font-medium">{humanizeModelName(r.model)}</span>,
    },
    {
      key: "rmse",
      header: "RMSE (OOS)",
      align: "right",
      sortValue: (r) => r.rmse,
      render: (r) => formatPercent(r.rmse, 2),
    },
    {
      key: "mae",
      header: "MAE (OOS)",
      align: "right",
      sortValue: (r) => r.mae,
      render: (r) => formatPercent(r.mae, 2),
    },
    {
      key: "r2_oos",
      header: "OOS R²",
      align: "right",
      sortValue: (r) => r.r2_oos,
      render: (r) => (
        <span className={valueToneClass(r.r2_oos)}>{formatRatio(r.r2_oos, 4)}</span>
      ),
    },
    {
      key: "directional_accuracy",
      header: "Dir. Accuracy",
      align: "right",
      sortValue: (r) => r.directional_accuracy,
      render: (r) => formatPercent(r.directional_accuracy, 1),
    },
    {
      key: "rmse_vs_zero_diff",
      header: "Δ RMSE vs Zero",
      align: "right",
      sortValue: (r) => r.rmse_vs_zero_diff,
      render: (r) => (
        <span className={r.rmse_vs_zero_diff < 0 ? "text-[var(--positive)]" : "text-[var(--negative)]"}>
          {formatPercent(r.rmse_vs_zero_diff, 3, true)}
        </span>
      ),
    },
    {
      key: "beats_hist_mean_rmse",
      header: "Beats Hist. Mean",
      render: (r) =>
        r.beats_hist_mean_rmse ? (
          <span className="font-mono text-[11px] font-semibold text-[var(--positive)]">Yes</span>
        ) : (
          <span className="font-mono text-[11px] text-[var(--text-muted)]">No</span>
        ),
    },
  ];

  const universeCols: ColumnDef<ForecastEvaluationMetricItem>[] = [
    { key: "ticker", header: "Ticker", sortValue: (r) => r.ticker, render: (r) => <span className="font-mono font-semibold">{r.ticker}</span> },
    { key: "model", header: "Model", sortValue: (r) => r.model, render: (r) => humanizeModelName(r.model) },
    { key: "test_obs", header: "Test Obs", align: "right", sortValue: (r) => r.test_obs, render: (r) => formatInteger(r.test_obs) },
    { key: "rmse", header: "RMSE", align: "right", sortValue: (r) => r.rmse, render: (r) => formatPercent(r.rmse, 2) },
    { key: "mae", header: "MAE", align: "right", sortValue: (r) => r.mae, render: (r) => formatPercent(r.mae, 2) },
    { key: "r2_oos", header: "OOS R²", align: "right", sortValue: (r) => r.r2_oos, render: (r) => <span className={valueToneClass(r.r2_oos)}>{formatRatio(r.r2_oos, 4)}</span> },
    { key: "directional_accuracy", header: "Dir. Acc.", align: "right", sortValue: (r) => r.directional_accuracy, render: (r) => formatPercent(r.directional_accuracy, 1) },
    { key: "prediction_bias", header: "Pred. Bias", align: "right", sortValue: (r) => r.prediction_bias, render: (r) => formatPercent(r.prediction_bias, 3, true) },
  ];

  const latest = latestQuery.data;
  const evalData = evalQuery.data;

  return (
    <div className="space-y-4">
      <ControlBar
        tickers={tickers}
        selectedTicker={selectedTicker}
        onSelectTicker={setSelectedTicker}
        showDateRange={false}
        onRefresh={() => {
          refreshWorkspace();
          latestQuery.refetch(true);
          evalQuery.refetch(true);
          compQuery.refetch(true);
        }}
      />

      {/* Explicit Honest Live Forecast Availability Panel */}
      {latestQuery.error ? (
        <ErrorPanel error={latestQuery.error} onRetry={() => latestQuery.refetch(true)} />
      ) : latestQuery.loading && !latest ? (
        <LoadingPanel label={`Checking forecast artifact status for ${selectedTicker}...`} heightClass="h-32" />
      ) : latest ? (
        <section
          aria-label="Live forecast availability status"
          className="rounded border border-[#e6c999] bg-[var(--bg-surface)]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] bg-[var(--warning-soft)] px-4 py-2.5">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 text-[var(--warning)]" />
              <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">
                Live {latest.forecast_horizon_sessions}-Trading-Day Forecast Status ({latest.ticker})
              </h2>
            </div>
            <span className="rounded border border-[#d6b37a] bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[11px] font-semibold uppercase text-[var(--warning)]">
              {latest.status}
            </span>
          </div>
          <div className="grid grid-cols-1 gap-4 p-4 lg:grid-cols-3">
            <div className="space-y-1.5 text-xs lg:col-span-2">
              <p className="font-medium text-[var(--text-primary)]">
                {latest.available
                  ? `Model: ${latest.model_name} (${latest.prediction_date})`
                  : "Serialized Live Inference Model Unavailable"}
              </p>
              <p className="text-[var(--text-secondary)]">
                {latest.reason ??
                  "No serialized predictive artifact is present in models/. Historical research and held-out benchmark evaluations are shown below without fabricating live forecasts."}
              </p>
            </div>
            <div className="space-y-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-2 text-[11px]">
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Target Horizon</span>
                <span className="font-mono font-medium">{latest.forecast_horizon_sessions} trading days</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Latest Feature Date</span>
                <span className="font-mono font-medium">
                  {String(latest.model_metadata["latest_feature_date"] ?? "—")}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--text-secondary)]">Retraining on GET</span>
                <span className="font-mono font-semibold text-[var(--positive)]">Disabled (false)</span>
              </div>
            </div>
          </div>
        </section>
      ) : null}

      {evalQuery.error ? (
        <ErrorPanel error={evalQuery.error} onRetry={() => evalQuery.refetch(true)} />
      ) : evalQuery.loading && !evalData ? (
        <LoadingPanel label="Loading held-out model evaluation benchmarks..." heightClass="h-32" />
      ) : evalData ? (
        <>
          <MetricStrip
            columns={4}
            items={[
              { label: "Held-Out Test Window", value: `${evalData.evaluation_start_date} → ${evalData.evaluation_end_date}`, sublabel: `${formatInteger(evalData.test_sample_size)} untouched sessions` },
              { label: "Purge Gap Enforced", value: `${evalData.purge_gap_sessions} Sessions`, sublabel: "Prevents 5d target overlap leakage" },
              { label: "Evaluated Models", value: String(evalData.models.length), sublabel: "2 baselines + 2 regularized ML" },
              {
                label: "Best Held-Out RMSE",
                value: formatPercent(
                  Math.min(...evalData.baseline_comparisons.map((b) => b.rmse)),
                  2,
                ),
                sublabel: humanizeModelName(
                  [...evalData.baseline_comparisons].sort((a, b) => a.rmse - b.rmse)[0]?.model ?? "",
                ),
              },
            ]}
          />

          <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
            <ChartFrame
              title={`${selectedTicker} Held-Out RMSE Comparison (Lower is Better)`}
              subtitle="Five-trading-day forward return error on chronological out-of-sample test set."
            >
              <HorizontalComparisonChart
                items={evalData.baseline_comparisons.map((b) => ({
                  label: humanizeModelName(b.model),
                  value: b.rmse,
                  displayValue: `${formatPercent(b.rmse, 2)} (R² ${formatRatio(b.r2_oos, 4)})`,
                  color: b.model.includes("baseline") ? "#64748b" : "#12385b",
                }))}
              />
            </ChartFrame>

            <section className="space-y-2 xl:col-span-2">
              <h2 className="text-[13px] font-semibold">
                {selectedTicker} Baseline & Model Benchmark Table
              </h2>
              <DataTable
                rows={evalData.baseline_comparisons}
                columns={baselineCols}
                rowKey={(r) => r.model}
                initialSortKey="rmse"
                initialSortDir="asc"
              />
            </section>
          </div>
        </>
      ) : null}

      {compQuery.data ? (
        <section className="space-y-2">
          <h2 className="text-[13px] font-semibold">
            Cross-Universe Held-Out Evaluation Summary ({compQuery.data.tickers.join(", ")})
          </h2>
          <DataTable
            rows={compQuery.data.results}
            columns={universeCols}
            rowKey={(r) => `${r.ticker}-${r.model}`}
            pageSize={12}
            initialSortKey="ticker"
            initialSortDir="asc"
          />
        </section>
      ) : null}

      <NoticeStrip
        tone="warning"
        title="Research Disclaimer"
        body={
          evalData?.disclaimer ??
          latest?.disclaimer ??
          "Research-only output. Five-trading-day equity return models demonstrate weak out-of-sample predictive power (near-zero or negative R²). Never use as a trading signal."
        }
      />
    </div>
  );
}
