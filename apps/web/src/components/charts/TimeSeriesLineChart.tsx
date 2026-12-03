"use client";

import React, { useMemo, useState } from "react";
import {
  niceLinearTicks,
  pickDateTickIndices,
  useChartWidth,
} from "@/components/charts/ChartFrame";

export interface LineSeriesDef {
  key: string;
  label: string;
  color: string;
  dashed?: boolean;
}

export interface TimeSeriesPoint {
  date: string;
  values: Record<string, number | null | undefined>;
}

export function TimeSeriesLineChart({
  data,
  series,
  valueFormatter,
  height = 290,
  zeroLine = false,
  ariaLabel,
}: {
  data: TimeSeriesPoint[];
  series: LineSeriesDef[];
  valueFormatter: (value: number) => string;
  height?: number;
  zeroLine?: boolean;
  ariaLabel: string;
}) {
  const { ref, width } = useChartWidth(720);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const margin = { top: 14, right: 16, bottom: 28, left: 64 };
  const plotW = Math.max(100, width - margin.left - margin.right);
  const plotH = Math.max(80, height - margin.top - margin.bottom);

  const { yTicks, yMin, yMax } = useMemo(() => {
    let min = Infinity;
    let max = -Infinity;
    for (const pt of data) {
      for (const s of series) {
        const v = pt.values[s.key];
        if (typeof v === "number" && Number.isFinite(v)) {
          if (v < min) min = v;
          if (v > max) max = v;
        }
      }
    }
    if (zeroLine) {
      min = Math.min(min, 0);
      max = Math.max(max, 0);
    }
    if (!Number.isFinite(min) || !Number.isFinite(max)) {
      return { yTicks: [0], yMin: 0, yMax: 1 };
    }
    const ticks = niceLinearTicks(min, max, 5);
    return {
      yTicks: ticks,
      yMin: ticks[0] ?? min,
      yMax: ticks[ticks.length - 1] ?? max,
    };
  }, [data, series, zeroLine]);

  const xScale = (idx: number) => {
    if (data.length <= 1) return margin.left + plotW / 2;
    return margin.left + (idx / (data.length - 1)) * plotW;
  };

  const yScale = (val: number) => {
    const span = yMax - yMin || 1;
    return margin.top + plotH - ((val - yMin) / span) * plotH;
  };

  // Break SVG polylines whenever null gaps appear so missing sessions are never interpolated
  const buildSegments = (key: string): string[] => {
    const paths: string[] = [];
    let current = "";
    data.forEach((pt, idx) => {
      const v = pt.values[key];
      if (typeof v === "number" && Number.isFinite(v)) {
        const cmd = current === "" ? "M" : "L";
        current += `${cmd}${xScale(idx).toFixed(1)},${yScale(v).toFixed(1)} `;
      } else if (current !== "") {
        paths.push(current.trim());
        current = "";
      }
    });
    if (current !== "") paths.push(current.trim());
    return paths;
  };

  const xTickIndices = useMemo(
    () => pickDateTickIndices(data.length, width < 580 ? 4 : 6),
    [data.length, width],
  );

  const handlePointerMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (data.length === 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = e.clientX - rect.left - margin.left;
    const ratio = Math.max(0, Math.min(1, relX / plotW));
    const idx = Math.round(ratio * (data.length - 1));
    setHoverIdx(idx);
  };

  const hovered = hoverIdx !== null ? data[hoverIdx] : undefined;

  return (
    <div ref={ref} className="relative w-full select-none">
      {data.length === 0 ? (
        <div className="flex h-48 items-center justify-center text-xs text-[var(--text-muted)]">
          No observations in the selected window.
        </div>
      ) : (
        <>
          <svg
            width={width}
            height={height}
            role="img"
            aria-label={ariaLabel}
            className="block w-full overflow-visible"
            onMouseMove={handlePointerMove}
            onMouseLeave={() => setHoverIdx(null)}
          >
            {/* Horizontal gridlines + Y labels */}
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
                    {valueFormatter(tick)}
                  </text>
                </g>
              );
            })}

            {zeroLine && yMin <= 0 && yMax >= 0 ? (
              <line
                x1={margin.left}
                x2={margin.left + plotW}
                y1={yScale(0)}
                y2={yScale(0)}
                stroke="#94a3b8"
                strokeDasharray="3 3"
                strokeWidth={1}
              />
            ) : null}

            {/* X date ticks */}
            {xTickIndices.map((idx) => {
              const pt = data[idx];
              if (!pt) return null;
              const x = xScale(idx);
              return (
                <text
                  key={`${pt.date}-${idx}`}
                  x={x}
                  y={margin.top + plotH + 18}
                  textAnchor={idx === 0 ? "start" : idx === data.length - 1 ? "end" : "middle"}
                  className="fill-[var(--text-muted)] font-mono text-[10px]"
                >
                  {pt.date}
                </text>
              );
            })}

            {/* Data lines */}
            {series.map((s) =>
              buildSegments(s.key).map((d, segIdx) => (
                <path
                  key={`${s.key}-${segIdx}`}
                  d={d}
                  fill="none"
                  stroke={s.color}
                  strokeWidth={s.dashed ? 1.4 : 1.8}
                  strokeDasharray={s.dashed ? "4 3" : undefined}
                />
              )),
            )}

            {/* Interactive crosshair */}
            {hovered && hoverIdx !== null ? (
              <g>
                <line
                  x1={xScale(hoverIdx)}
                  x2={xScale(hoverIdx)}
                  y1={margin.top}
                  y2={margin.top + plotH}
                  stroke="#64748b"
                  strokeDasharray="3 2"
                  strokeWidth={1}
                />
                {series.map((s) => {
                  const val = hovered.values[s.key];
                  if (typeof val !== "number" || !Number.isFinite(val)) return null;
                  return (
                    <circle
                      key={s.key}
                      cx={xScale(hoverIdx)}
                      cy={yScale(val)}
                      r={3.5}
                      fill={s.color}
                      stroke="#ffffff"
                      strokeWidth={1.5}
                    />
                  );
                })}
              </g>
            ) : null}
          </svg>

          {hovered && hoverIdx !== null ? (
            <div
              className="pointer-events-none absolute top-2 z-20 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-[11px] shadow-sm"
              style={{
                left:
                  xScale(hoverIdx) > width * 0.65
                    ? `${Math.max(8, xScale(hoverIdx) - 180)}px`
                    : `${Math.min(width - 180, xScale(hoverIdx) + 12)}px`,
              }}
            >
              <div className="font-mono font-semibold text-[var(--text-primary)]">
                {hovered.date}
              </div>
              {series.map((s) => {
                const v = hovered.values[s.key];
                return (
                  <div key={s.key} className="mt-0.5 flex items-center justify-between gap-3">
                    <span className="flex items-center gap-1.5 text-[var(--text-secondary)]">
                      <span
                        className="inline-block h-2 w-2 rounded-full"
                        style={{ backgroundColor: s.color }}
                      />
                      {s.label}
                    </span>
                    <span className="font-mono font-medium tabular-nums text-[var(--text-primary)]">
                      {typeof v === "number" && Number.isFinite(v) ? valueFormatter(v) : "—"}
                    </span>
                  </div>
                );
              })}
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
