"use client";

import React, { useMemo, useState } from "react";
import {
  niceLinearTicks,
  pickDateTickIndices,
  useChartWidth,
} from "@/components/charts/ChartFrame";
import { formatPercent } from "@/lib/formatting/numbers";
import type { RegimeHistoryPoint } from "@/types/api";

const REGIME_BG: Record<string, string> = {
  "Low Volatility": "rgba(21, 115, 71, 0.10)",
  "Normal Volatility": "rgba(100, 116, 139, 0.08)",
  "High Volatility": "rgba(180, 35, 24, 0.14)",
};

export function RegimeTimelineChart({
  records,
  lowThreshold,
  highThreshold,
  height = 280,
}: {
  records: RegimeHistoryPoint[];
  lowThreshold: number;
  highThreshold: number;
  height?: number;
}) {
  const { ref, width } = useChartWidth(720);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const margin = { top: 14, right: 16, bottom: 28, left: 56 };
  const plotW = Math.max(100, width - margin.left - margin.right);
  const plotH = Math.max(80, height - margin.top - margin.bottom);

  const { yTicks, yMin, yMax } = useMemo(() => {
    const vals = records
      .map((r) => r.vol_20d)
      .filter((v): v is number => typeof v === "number" && Number.isFinite(v));
    const maxV = Math.max(...vals, highThreshold * 1.15, 0.25);
    const ticks = niceLinearTicks(0, maxV, 5).filter((t) => t >= 0);
    return { yTicks: ticks, yMin: ticks[0] ?? 0, yMax: ticks[ticks.length - 1] ?? maxV };
  }, [records, highThreshold]);

  const xScale = (idx: number) =>
    records.length <= 1
      ? margin.left + plotW / 2
      : margin.left + (idx / (records.length - 1)) * plotW;

  const yScale = (v: number) => {
    const span = yMax - yMin || 0.1;
    return margin.top + plotH - ((v - yMin) / span) * plotH;
  };

  // Group contiguous regime spans so SVG paints clean background bands instead of 1 rect per bar
  const bands = useMemo(() => {
    const out: Array<{ startIdx: number; endIdx: number; regime: string }> = [];
    for (let i = 0; i < records.length; i++) {
      const reg = records[i]?.regime;
      if (!reg) continue;
      const prev = out[out.length - 1];
      if (prev && prev.regime === reg && prev.endIdx === i - 1) {
        prev.endIdx = i;
      } else {
        out.push({ startIdx: i, endIdx: i, regime: reg });
      }
    }
    return out;
  }, [records]);

  const lineSegments = useMemo(() => {
    const span = yMax - yMin || 0.1;
    const xAt = (idx: number) =>
      records.length <= 1
        ? margin.left + plotW / 2
        : margin.left + (idx / (records.length - 1)) * plotW;
    const yAt = (v: number) => margin.top + plotH - ((v - yMin) / span) * plotH;

    const paths: string[] = [];
    let current = "";
    records.forEach((pt, idx) => {
      if (typeof pt.vol_20d === "number" && Number.isFinite(pt.vol_20d)) {
        const cmd = current === "" ? "M" : "L";
        current += `${cmd}${xAt(idx).toFixed(1)},${yAt(pt.vol_20d).toFixed(1)} `;
      } else if (current !== "") {
        paths.push(current.trim());
        current = "";
      }
    });
    if (current !== "") paths.push(current.trim());
    return paths;
  }, [records, margin.left, margin.top, plotW, plotH, yMin, yMax]);

  const xTickIndices = useMemo(() => pickDateTickIndices(records.length, 6), [records.length]);
  const hovered = hoverIdx !== null ? records[hoverIdx] : undefined;

  return (
    <div ref={ref} className="relative w-full select-none">
      {records.length === 0 ? (
        <div className="flex h-48 items-center justify-center text-xs text-[var(--text-muted)]">
          No regime observations available.
        </div>
      ) : (
        <>
          <svg
            width={width}
            height={height}
            role="img"
            aria-label="Trailing 20-day volatility regime timeline"
            className="block w-full overflow-visible"
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const relX = e.clientX - rect.left - margin.left;
              const ratio = Math.max(0, Math.min(1, relX / plotW));
              setHoverIdx(Math.round(ratio * (records.length - 1)));
            }}
            onMouseLeave={() => setHoverIdx(null)}
          >
            {/* Background regime bands */}
            {bands.map((b, i) => {
              const x1 = xScale(b.startIdx);
              const x2 = xScale(Math.min(records.length - 1, b.endIdx + 1));
              return (
                <rect
                  key={`${b.regime}-${i}`}
                  x={x1}
                  y={margin.top}
                  width={Math.max(1, x2 - x1)}
                  height={plotH}
                  fill={REGIME_BG[b.regime] ?? "transparent"}
                />
              );
            })}

            {yTicks.map((tick) => {
              const y = yScale(tick);
              return (
                <g key={tick}>
                  <line
                    x1={margin.left}
                    x2={margin.left + plotW}
                    y1={y}
                    y2={y}
                    stroke="#e5e9ef"
                    strokeWidth={1}
                  />
                  <text
                    x={margin.left - 8}
                    y={y + 3.5}
                    textAnchor="end"
                    className="fill-[var(--text-muted)] font-mono text-[10px]"
                  >
                    {formatPercent(tick, 0)}
                  </text>
                </g>
              );
            })}

            {/* Calibrated tertile thresholds */}
            {[
              { val: lowThreshold, color: "#157347", label: "Low/Normal" },
              { val: highThreshold, color: "#b42318", label: "Normal/High" },
            ].map((th) => (
              <line
                key={th.label}
                x1={margin.left}
                x2={margin.left + plotW}
                y1={yScale(th.val)}
                y2={yScale(th.val)}
                stroke={th.color}
                strokeDasharray="4 3"
                strokeWidth={1}
              />
            ))}

            {lineSegments.map((d, i) => (
              <path key={i} d={d} fill="none" stroke="#12385b" strokeWidth={1.7} />
            ))}

            {xTickIndices.map((idx) => {
              const pt = records[idx];
              if (!pt) return null;
              return (
                <text
                  key={`${pt.date}-${idx}`}
                  x={xScale(idx)}
                  y={margin.top + plotH + 18}
                  textAnchor={idx === 0 ? "start" : idx === records.length - 1 ? "end" : "middle"}
                  className="fill-[var(--text-muted)] font-mono text-[10px]"
                >
                  {pt.date}
                </text>
              );
            })}

            {hovered && hoverIdx !== null ? (
              <line
                x1={xScale(hoverIdx)}
                x2={xScale(hoverIdx)}
                y1={margin.top}
                y2={margin.top + plotH}
                stroke="#475569"
                strokeDasharray="3 2"
                strokeWidth={1}
              />
            ) : null}
          </svg>

          {hovered && hoverIdx !== null ? (
            <div
              className="pointer-events-none absolute top-2 z-20 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] shadow-sm"
              style={{
                left:
                  xScale(hoverIdx) > width * 0.65
                    ? `${Math.max(8, xScale(hoverIdx) - 195)}px`
                    : `${Math.min(width - 195, xScale(hoverIdx) + 12)}px`,
              }}
            >
              <div className="font-mono font-semibold">{hovered.date}</div>
              <div className="mt-0.5 flex justify-between gap-3">
                <span className="text-[var(--text-secondary)]">Regime</span>
                <span className="font-medium">{hovered.regime ?? "Warmup"}</span>
              </div>
              <div className="flex justify-between gap-3">
                <span className="text-[var(--text-secondary)]">20d Ann. Vol</span>
                <span className="font-mono">{formatPercent(hovered.vol_20d, 2)}</span>
              </div>
              <div className="flex justify-between gap-3">
                <span className="text-[var(--text-secondary)]">Sample Split</span>
                <span className="font-mono">{hovered.split}</span>
              </div>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
