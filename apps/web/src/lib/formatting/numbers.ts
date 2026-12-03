export type DateRangePreset = "3M" | "6M" | "1Y" | "3Y" | "5Y" | "ALL";

export function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function formatCurrency(value: number | null | undefined, decimals = 2): string {
  if (!isFiniteNumber(value)) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

export function formatSignedCurrencyChange(
  value: number | null | undefined,
  decimals = 2,
): string {
  if (!isFiniteNumber(value)) return "—";
  const sign = value > 0 ? "+" : value < 0 ? "-" : "";
  const formatted = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Math.abs(value));
  return `${sign}$${formatted}`;
}

export function formatPercent(
  value: number | null | undefined,
  decimals = 2,
  signed = false,
): string {
  if (!isFiniteNumber(value)) return "—";
  const pct = value * 100;
  const prefix = signed && pct > 0 ? "+" : "";
  return `${prefix}${pct.toFixed(decimals)}%`;
}

export function formatRatio(value: number | null | undefined, decimals = 2): string {
  if (!isFiniteNumber(value)) return "—";
  return value.toFixed(decimals);
}

export function formatInteger(value: number | null | undefined): string {
  if (!isFiniteNumber(value)) return "—";
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(value);
}

export function formatCompactVolume(value: number | null | undefined): string {
  if (!isFiniteNumber(value)) return "—";
  if (Math.abs(value) >= 1_000_000_000) return `${(value / 1_000_000_000).toFixed(2)}B`;
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (Math.abs(value) >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return String(Math.round(value));
}

export function formatDateShort(isoDate: string | null | undefined): string {
  if (!isoDate) return "—";
  return isoDate.slice(0, 10);
}

export function formatTimestampUTC(isoTs: string | null | undefined): string {
  if (!isoTs) return "—";
  const parsed = new Date(isoTs);
  if (Number.isNaN(parsed.getTime())) return isoTs;
  return parsed.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

export function computePresetDateRange(
  endIsoDate: string | null | undefined,
  preset: DateRangePreset,
): { startDate?: string; endDate?: string } {
  if (preset === "ALL" || !endIsoDate) {
    return {};
  }
  const end = new Date(`${endIsoDate.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(end.getTime())) return {};
  const start = new Date(end);
  switch (preset) {
    case "3M":
      start.setUTCMonth(start.getUTCMonth() - 3);
      break;
    case "6M":
      start.setUTCMonth(start.getUTCMonth() - 6);
      break;
    case "1Y":
      start.setUTCFullYear(start.getUTCFullYear() - 1);
      break;
    case "3Y":
      start.setUTCFullYear(start.getUTCFullYear() - 3);
      break;
    case "5Y":
      start.setUTCFullYear(start.getUTCFullYear() - 5);
      break;
  }
  return {
    startDate: start.toISOString().slice(0, 10),
    endDate: endIsoDate.slice(0, 10),
  };
}

export function humanizeModelName(model: string): string {
  const mapping: Record<string, string> = {
    zero_return_baseline: "Zero-Return Baseline",
    historical_mean_baseline: "Historical-Mean Baseline",
    ridge_regression: "Ridge Regression",
    random_forest: "Random Forest",
  };
  return mapping[model] ?? model.replace(/_/g, " ");
}

export function humanizeAnomalyType(anomalyType: string): string {
  const mapping: Record<string, string> = {
    return_outlier: "Return Outlier",
    volume_spike: "Volume Spike",
    volatility_spike: "Volatility Spike",
    price_range_outlier: "Price Range Outlier",
  };
  return mapping[anomalyType] ?? anomalyType.replace(/_/g, " ");
}

export function valueToneClass(value: number | null | undefined): string {
  if (!isFiniteNumber(value) || value === 0) return "text-[var(--text-primary)]";
  return value > 0 ? "text-[var(--positive)]" : "text-[var(--negative)]";
}

export function signedMarker(value: number | null | undefined): string {
  if (!isFiniteNumber(value) || value === 0) return "";
  return value > 0 ? "▲" : "▼";
}
