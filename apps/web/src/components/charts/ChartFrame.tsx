"use client";

import React, { useEffect, useRef, useState } from "react";

export function useChartWidth(initialWidth = 720): {
  ref: React.RefObject<HTMLDivElement | null>;
  width: number;
} {
  const ref = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(initialWidth);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      const next = Math.floor(el.clientWidth);
      if (next > 120) setWidth(next);
    };
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => update());
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return { ref, width };
}

export function niceLinearTicks(minVal: number, maxVal: number, count = 5): number[] {
  if (!Number.isFinite(minVal) || !Number.isFinite(maxVal)) return [0];
  if (minVal === maxVal) {
    const pad = Math.abs(minVal) * 0.05 || 1;
    minVal -= pad;
    maxVal += pad;
  }
  const span = maxVal - minVal;
  const rawStep = span / Math.max(1, count - 1);
  const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const norm = rawStep / mag;
  const niceNorm = norm <= 1.5 ? 1 : norm <= 3 ? 2 : norm <= 7 ? 5 : 10;
  const step = niceNorm * mag;
  const start = Math.floor(minVal / step) * step;
  const end = Math.ceil(maxVal / step) * step;
  const ticks: number[] = [];
  for (let v = start; v <= end + step * 0.25 && ticks.length < 10; v += step) {
    ticks.push(Number(v.toPrecision(10)));
  }
  return ticks;
}

export function pickDateTickIndices(length: number, maxTicks = 6): number[] {
  if (length <= 0) return [];
  if (length <= maxTicks) return Array.from({ length }, (_, i) => i);
  const step = (length - 1) / (maxTicks - 1);
  const set = new Set<number>();
  for (let i = 0; i < maxTicks; i++) {
    set.add(Math.round(i * step));
  }
  return Array.from(set);
}

export function ChartFrame({
  title,
  subtitle,
  rightSlot,
  footer,
  children,
}: {
  title: string;
  subtitle?: string;
  rightSlot?: React.ReactNode;
  footer?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-4 py-2.5">
        <div>
          <h2 className="text-[13px] font-semibold text-[var(--text-primary)]">{title}</h2>
          {subtitle ? (
            <p className="text-[11px] text-[var(--text-secondary)]">{subtitle}</p>
          ) : null}
        </div>
        {rightSlot ? <div className="flex flex-wrap items-center gap-2">{rightSlot}</div> : null}
      </div>
      <div className="p-3 sm:p-4">{children}</div>
      {footer ? (
        <div className="border-t border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-4 py-1.5 text-[11px] text-[var(--text-secondary)]">
          {footer}
        </div>
      ) : null}
    </section>
  );
}
