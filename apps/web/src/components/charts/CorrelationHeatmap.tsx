"use client";

import React, { useState } from "react";
import { formatRatio } from "@/lib/formatting/numbers";

function cellStyle(value: number | null | undefined): {
  backgroundColor: string;
  color: string;
} {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return { backgroundColor: "#f1f5f9", color: "#64748b" };
  }
  const clamped = Math.max(-1, Math.min(1, value));
  if (clamped >= 0) {
    const intensity = clamped;
    const r = Math.round(248 - intensity * (248 - 18));
    const g = Math.round(250 - intensity * (250 - 56));
    const b = Math.round(252 - intensity * (252 - 91));
    return {
      backgroundColor: `rgb(${r}, ${g}, ${b})`,
      color: intensity > 0.65 ? "#ffffff" : "#0f172a",
    };
  }
  const intensity = Math.abs(clamped);
  const r = Math.round(248 - intensity * (248 - 180));
  const g = Math.round(250 - intensity * (250 - 35));
  const b = Math.round(252 - intensity * (252 - 24));
  return {
    backgroundColor: `rgb(${r}, ${g}, ${b})`,
    color: intensity > 0.6 ? "#ffffff" : "#0f172a",
  };
}

export function CorrelationHeatmap({
  tickers,
  matrix,
  methodLabel,
}: {
  tickers: string[];
  matrix: Record<string, Record<string, number | null>>;
  methodLabel: string;
}) {
  const [hoveredPair, setHoveredPair] = useState<{
    row: string;
    col: string;
    value: number | null | undefined;
  } | null>(null);

  return (
    <div className="space-y-3">
      <div className="table-scroll overflow-x-auto">
        <table
          aria-label={`${methodLabel} correlation matrix`}
          className="w-full border-collapse text-xs"
        >
          <thead>
            <tr>
              <th className="border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-2 text-left font-medium text-[var(--text-secondary)]">
                {methodLabel}
              </th>
              {tickers.map((col) => (
                <th
                  key={col}
                  scope="col"
                  className="border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-2 text-center font-mono font-semibold text-[var(--text-primary)]"
                >
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tickers.map((row) => (
              <tr key={row}>
                <th
                  scope="row"
                  className="border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-2.5 text-left font-mono font-semibold text-[var(--text-primary)]"
                >
                  {row}
                </th>
                {tickers.map((col) => {
                  const val = matrix[row]?.[col];
                  const style = cellStyle(val);
                  return (
                    <td
                      key={`${row}-${col}`}
                      onMouseEnter={() => setHoveredPair({ row, col, value: val })}
                      onMouseLeave={() => setHoveredPair(null)}
                      style={style}
                      className="border border-[var(--border-hairline)] px-3 py-2.5 text-center font-mono text-xs font-semibold tabular-nums transition-opacity"
                    >
                      {formatRatio(val, 3)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-secondary)]">
        <div className="flex items-center gap-2">
          <span className="font-mono">-1.0</span>
          <div
            className="h-2.5 w-36 rounded-sm border border-[var(--border-hairline)]"
            style={{
              background: "linear-gradient(to right, #b42318, #f8fafc, #12385b)",
            }}
          />
          <span className="font-mono">+1.0</span>
        </div>
        <div className="font-mono">
          {hoveredPair
            ? `${hoveredPair.row} vs ${hoveredPair.col}: ${formatRatio(hoveredPair.value, 4)}`
            : "Hover a cell for 4-decimal precision"}
        </div>
      </div>
    </div>
  );
}
