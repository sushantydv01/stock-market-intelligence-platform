"use client";

import React from "react";

export interface HorizontalBarItem {
  label: string;
  value: number;
  displayValue: string;
  color?: string;
}

export function HorizontalComparisonChart({
  items,
  emptyLabel = "No data available.",
}: {
  items: HorizontalBarItem[];
  emptyLabel?: string;
}) {
  if (items.length === 0) {
    return (
      <div className="py-6 text-center text-xs text-[var(--text-muted)]">{emptyLabel}</div>
    );
  }
  const maxVal = Math.max(...items.map((i) => Math.abs(i.value)), 1e-9);

  return (
    <div className="space-y-2.5">
      {items.map((item) => {
        const widthPct = Math.max(2, (Math.abs(item.value) / maxVal) * 100);
        return (
          <div key={item.label} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-[var(--text-primary)]">{item.label}</span>
              <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {item.displayValue}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-sm bg-[var(--bg-subtle)]">
              <div
                className="h-full rounded-sm transition-all"
                style={{
                  width: `${widthPct}%`,
                  backgroundColor: item.color ?? "var(--accent-navy)",
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
