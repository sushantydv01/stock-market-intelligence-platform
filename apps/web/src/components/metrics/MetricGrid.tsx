"use client";

import React from "react";

export interface MetricItem {
  label: string;
  value: string;
  sublabel?: string;
  tone?: "positive" | "negative" | "neutral" | "muted";
}

const TONE_CLASS: Record<NonNullable<MetricItem["tone"]>, string> = {
  positive: "text-[var(--positive)]",
  negative: "text-[var(--negative)]",
  neutral: "text-[var(--text-primary)]",
  muted: "text-[var(--text-muted)]",
};

export function MetricStrip({
  items,
  columns = 4,
}: {
  items: MetricItem[];
  columns?: 3 | 4 | 5 | 6;
}) {
  const gridCols =
    columns === 3
      ? "grid-cols-1 sm:grid-cols-3"
      : columns === 5
        ? "grid-cols-2 sm:grid-cols-3 lg:grid-cols-5"
        : columns === 6
          ? "grid-cols-2 sm:grid-cols-3 lg:grid-cols-6"
          : "grid-cols-2 lg:grid-cols-4";

  return (
    <div
      className={`grid ${gridCols} gap-px overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--border-hairline)]`}
    >
      {items.map((item, idx) => (
        <div
          key={`${item.label}-${idx}`}
          className="bg-[var(--bg-surface)] px-3.5 py-2.5"
        >
          <div className="text-[11px] font-medium text-[var(--text-muted)]">{item.label}</div>
          <div
            className={`mt-1 font-mono text-base font-semibold tracking-tight tabular-nums ${
              TONE_CLASS[item.tone ?? "neutral"]
            }`}
          >
            {item.value}
          </div>
          {item.sublabel ? (
            <div className="mt-0.5 text-[11px] text-[var(--text-secondary)]">{item.sublabel}</div>
          ) : null}
        </div>
      ))}
    </div>
  );
}
