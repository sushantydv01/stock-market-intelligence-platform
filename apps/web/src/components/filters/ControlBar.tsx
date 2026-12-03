"use client";

import React from "react";
import { RefreshCw } from "lucide-react";
import type { DateRangePreset } from "@/lib/formatting/numbers";
import type { TickerAvailabilityItem } from "@/types/api";

const PRESETS: DateRangePreset[] = ["3M", "6M", "1Y", "3Y", "5Y", "ALL"];

export function ControlBar({
  tickers,
  selectedTicker,
  onSelectTicker,
  showTicker = true,
  preset,
  onSelectPreset,
  startDate,
  endDate,
  onStartDateChange,
  onEndDateChange,
  showDateRange = true,
  onRefresh,
  extraControls,
}: {
  tickers?: TickerAvailabilityItem[];
  selectedTicker?: string;
  onSelectTicker?: (ticker: string) => void;
  showTicker?: boolean;
  preset?: DateRangePreset;
  onSelectPreset?: (preset: DateRangePreset) => void;
  startDate?: string;
  endDate?: string;
  onStartDateChange?: (val: string) => void;
  onEndDateChange?: (val: string) => void;
  showDateRange?: boolean;
  onRefresh?: () => void;
  extraControls?: React.ReactNode;
}) {
  const tickerList =
    tickers && tickers.length > 0
      ? tickers.map((t) => t.ticker)
      : ["AAPL", "MSFT", "SPY"];

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3.5 py-2.5">
      <div className="flex flex-wrap items-center gap-3">
        {showTicker && onSelectTicker ? (
          <label className="flex items-center gap-2 text-xs font-medium text-[var(--text-secondary)]">
            <span>Instrument</span>
            <select
              aria-label="Select instrument ticker"
              value={selectedTicker}
              onChange={(e) => onSelectTicker(e.target.value)}
              className="rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1 font-mono text-xs font-semibold text-[var(--text-primary)] focus:border-[var(--accent-navy)] focus:outline-none"
            >
              {tickerList.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        {showDateRange && preset && onSelectPreset ? (
          <div className="flex items-center gap-1" role="group" aria-label="Date range presets">
            {PRESETS.map((p) => {
              const active = preset === p;
              return (
                <button
                  key={p}
                  type="button"
                  onClick={() => onSelectPreset(p)}
                  aria-pressed={active}
                  className={`rounded px-2 py-1 font-mono text-[11px] font-medium transition-colors ${
                    active
                      ? "bg-[var(--accent-navy)] text-white"
                      : "bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {p}
                </button>
              );
            })}
          </div>
        ) : null}

        {showDateRange && onStartDateChange && onEndDateChange ? (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
              <span>From</span>
              <input
                type="date"
                aria-label="Start date"
                value={startDate ?? ""}
                onChange={(e) => onStartDateChange(e.target.value)}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-xs text-[var(--text-primary)] focus:border-[var(--accent-navy)] focus:outline-none"
              />
            </label>
            <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
              <span>To</span>
              <input
                type="date"
                aria-label="End date"
                value={endDate ?? ""}
                onChange={(e) => onEndDateChange(e.target.value)}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-xs text-[var(--text-primary)] focus:border-[var(--accent-navy)] focus:outline-none"
              />
            </label>
          </div>
        ) : null}

        {extraControls}
      </div>

      {onRefresh ? (
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
        >
          <RefreshCw className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
          Refresh
        </button>
      ) : null}
    </div>
  );
}
