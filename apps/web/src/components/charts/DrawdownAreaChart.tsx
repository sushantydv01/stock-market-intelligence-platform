"use client";

import React, { useMemo, useState } from "react";
import {
  niceLinearTicks,
  pickDateTickIndices,
  useChartWidth,
} from "@/components/charts/ChartFrame";
import { formatPercent } from "@/lib/formatting/numbers";
import type { DrawdownPoint } from "@/types/api";

export function DrawdownAreaChart({
  series,
  height = 240,
}: {
  series: DrawdownPoint[];
  height?: number;
}) {
  const { ref, width } = useChartWidth(720);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const margin = { top: 12, right: 16, bottom: 28, left: 56 };
  const plotW = Math.max(100, width - margin.left - margin.right);
  const plotH = Math.max(70, height - margin.top - margin.bottom);

  const { yMin, yTicks } = useMemo(() => {
    if (series.length === 0) return { yMin: -0.2, yTicks: [-0.2, -0.1, 0] };
    const minVal = Math.min(...series.map((d) => d.drawdown), -0.01);
    const ticks = niceLinearTicks(minVal, 0, 5).filter((v) => v <= 0.0001);
    if (!ticks.includes(0)) ticks.push(0);
    return { yMin: ticks[0] ?? minVal, yTicks: ticks };
  }, [series]);

  const xScale = (idx: number) =>
    series.length <= 1 ? margin.left + plotW / 2 : margin.left + (idx / (series.length - 1)) * plotW;

  const yScale = (dd: number) => {
    const span = 0 - yMin || 0.1;
    return margin.top + ((0 - dd) / span) * plotH;
  };

  const { linePath, areaPath } = useMemo(() => {
    if (series.length === 0) return { linePath: "", areaPath: "" };
    const span = 0 - yMin || 0.1;
    const xAt = (idx: number) =>
      series.length <= 1
        ? margin.left + plotW / 2
        : margin.left + (idx / (series.length - 1)) * plotW;
    const yAt = (dd: number) => margin.top + ((0 - dd) / span) * plotH;

    const line = series
      .map((pt, i) => `${i === 0 ? "M" : "L"}${xAt(i).toFixed(1)},${yAt(pt.drawdown).toFixed(1)}`)
      .join(" ");
    const zeroY = yAt(0).toFixed(1);
    const firstX = xAt(0).toFixed(1);
    const lastX = xAt(series.length - 1).toFixed(1);
    return { linePath: line, areaPath: `${line} L${lastX},${zeroY} L${firstX},${zeroY} Z` };
  }, [series, margin.left, margin.top, plotW, plotH, yMin]);

  const xTickIndices = useMemo(
    () => pickDateTickIndices(series.length, width < 580 ? 4 : 6),
    [series.length, width],
  );
  const hovered = hoverIdx !== null ? series[hoverIdx] : undefined;

  return (
    <div ref={ref} className="relative w-full select-none">
      {series.length === 0 ? (
        <div className="flex h-44 items-center justify-center text-xs text-[var(--text-muted)]">
          No drawdown observations available.
        </div>
      ) : (
        <>
          <svg
            width={width}
            height={height}
            role="img"
            aria-label="Underwater drawdown chart from previous peaks"
            className="block w-full overflow-visible"
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const relX = e.clientX - rect.left - margin.left;
              const ratio = Math.max(0, Math.min(1, relX / plotW));
              setHoverIdx(Math.round(ratio * (series.length - 1)));
            }}
            onMouseLeave={() => setHoverIdx(null)}
          >
            {yTicks.map((tick) => {
              const y = yScale(tick);
              return (
                <g key={tick}>
                  <line
                    x1={margin.left}
                    x2={margin.left + plotW}
                    y1={y}
                    y2={y}
                    stroke={tick === 0 ? "#94a3b8" : "#e5e9ef"}
                    strokeWidth={1}
                  />
                  <text
                    x={margin.left - 8}
                    y={y + 3.5}
                    textAnchor="end"
                    className="fill-[var(--text-muted)] font-mono text-[10px]"
                  >
                    {formatPercent(tick, 1)}
                  </text>
                </g>
              );
            })}

            <path d={areaPath} fill="rgba(180, 35, 24, 0.14)" />
            <path d={linePath} fill="none" stroke="#b42318" strokeWidth={1.6} />

            {xTickIndices.map((idx) => {
              const pt = series[idx];
              if (!pt) return null;
              return (
                <text
                  key={`${pt.date}-${idx}`}
                  x={xScale(idx)}
                  y={margin.top + plotH + 18}
                  textAnchor={idx === 0 ? "start" : idx === series.length - 1 ? "end" : "middle"}
                  className="fill-[var(--text-muted)] font-mono text-[10px]"
                >
                  {pt.date}
                </text>
              );
            })}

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
                <circle
                  cx={xScale(hoverIdx)}
                  cy={yScale(hovered.drawdown)}
                  r={3.5}
                  fill="#b42318"
                  stroke="#ffffff"
                  strokeWidth={1.5}
                />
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
              <div className="font-mono font-semibold">{hovered.date}</div>
              <div className="mt-0.5 flex justify-between gap-3">
                <span className="text-[var(--text-secondary)]">Drawdown</span>
                <span className="font-mono font-medium text-[var(--negative)]">
                  {formatPercent(hovered.drawdown, 2)}
                </span>
              </div>
              <div className="flex justify-between gap-3">
                <span className="text-[var(--text-secondary)]">Underwater streak</span>
                <span className="font-mono">{hovered.drawdown_duration_days}d</span>
              </div>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
