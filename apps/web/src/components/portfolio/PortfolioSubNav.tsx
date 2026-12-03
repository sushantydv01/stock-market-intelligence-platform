"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useWorkspace, validateDraftLocal } from "@/components/layout/WorkspaceContext";
import { formatCurrency } from "@/lib/formatting/numbers";

const STRATEGY_LABEL: Record<string, string> = {
  buy_and_hold: "Buy & Hold",
  monthly: "Monthly Rebal.",
  quarterly: "Quarterly Rebal.",
  annual: "Annual Rebal.",
};

const TABS = [
  { href: "/portfolios", label: "Builder" },
  { href: "/portfolios/overview", label: "Overview" },
  { href: "/portfolios/risk", label: "Risk & Benchmark" },
  { href: "/portfolios/compare", label: "Comparison" },
];

export function PortfolioSubNav({ rightAction }: { rightAction?: React.ReactNode }) {
  const pathname = usePathname();
  const { portfolioDraft } = useWorkspace();
  const check = validateDraftLocal(portfolioDraft);

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3.5 py-2">
      <div className="flex flex-wrap items-center gap-1" role="navigation" aria-label="Portfolio sections">
        {TABS.map((tab) => {
          const active = pathname === tab.href;
          return (
            <Link
              key={tab.href}
              href={tab.href}
              aria-current={active ? "page" : undefined}
              className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                active
                  ? "bg-[var(--accent-navy)] text-white"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
              }`}
            >
              {tab.label}
            </Link>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-3 text-[11px] text-[var(--text-secondary)]">
        <span className="font-mono">
          {portfolioDraft.allocations.map((a) => `${a.ticker} ${a.weightPct || 0}%`).join(" / ")}
        </span>
        <span>·</span>
        <span className="font-mono">{formatCurrency(Number(portfolioDraft.initialCapital) || 0, 0)}</span>
        <span>·</span>
        <span>{STRATEGY_LABEL[portfolioDraft.strategy] ?? portfolioDraft.strategy}</span>
        {!check.valid ? (
          <span className="rounded bg-[var(--negative-soft)] px-1.5 py-0.5 font-medium text-[var(--negative)]">
            Allocation Invalid
          </span>
        ) : null}
        {rightAction}
      </div>
    </div>
  );
}
