import { describe, expect, it } from "vitest";
import {
  computePresetDateRange,
  formatCompactVolume,
  formatCurrency,
  formatPercent,
  formatRatio,
  humanizeAnomalyType,
  humanizeModelName,
} from "@/lib/formatting/numbers";

describe("number & date formatting helpers", () => {
  it("handles null, undefined, NaN, and Infinity safely without fabricating numbers", () => {
    expect(formatCurrency(null)).toBe("—");
    expect(formatCurrency(Number.NaN)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
    expect(formatRatio(Number.POSITIVE_INFINITY)).toBe("—");
    expect(formatCompactVolume(null)).toBe("—");
  });

  it("formats prices, signed returns, ratios, and volumes cleanly", () => {
    expect(formatCurrency(189.456)).toBe("$189.46");
    expect(formatPercent(0.0523, 2, true)).toBe("+5.23%");
    expect(formatPercent(-0.1234, 2, true)).toBe("-12.34%");
    expect(formatRatio(0.9622, 2)).toBe("0.96");
    expect(formatCompactVolume(45_200_000)).toBe("45.20M");
  });

  it("anchors preset date ranges cleanly to latest bar date", () => {
    expect(computePresetDateRange("2026-12-03", "1Y")).toEqual({
      startDate: "2025-12-03",
      endDate: "2026-12-03",
    });
    expect(computePresetDateRange("2026-12-03", "ALL")).toEqual({});
  });

  it("humanizes model and anomaly categories", () => {
    expect(humanizeModelName("zero_return_baseline")).toBe("Zero-Return Baseline");
    expect(humanizeAnomalyType("price_range_outlier")).toBe("Price Range Outlier");
  });
});
