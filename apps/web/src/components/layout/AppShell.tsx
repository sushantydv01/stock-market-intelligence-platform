"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X } from "lucide-react";
import { useWorkspace } from "@/components/layout/WorkspaceContext";
import { formatDateShort } from "@/lib/formatting/numbers";

interface NavItem {
  href: string;
  label: string;
  sectionTitle: string;
  group: "Market & Data" | "Quant Analytics" | "Portfolio Analytics" | "Research Models";
}

const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Overview", sectionTitle: "Market Overview", group: "Market & Data" },
  {
    href: "/market",
    label: "Market Data",
    sectionTitle: "Market Data & Corporate Actions",
    group: "Market & Data",
  },
  {
    href: "/performance",
    label: "Performance",
    sectionTitle: "Performance Analytics",
    group: "Quant Analytics",
  },
  {
    href: "/risk",
    label: "Risk Analytics",
    sectionTitle: "Risk & Efficiency Analytics",
    group: "Quant Analytics",
  },
  {
    href: "/correlation",
    label: "Correlation",
    sectionTitle: "Cross-Asset Return Correlation",
    group: "Quant Analytics",
  },
  {
    href: "/portfolios",
    label: "Portfolio Builder",
    sectionTitle: "Hypothetical Portfolio Builder",
    group: "Portfolio Analytics",
  },
  {
    href: "/portfolios/overview",
    label: "Portfolio Overview",
    sectionTitle: "Portfolio Performance & Attribution",
    group: "Portfolio Analytics",
  },
  {
    href: "/portfolios/risk",
    label: "Portfolio Risk",
    sectionTitle: "Portfolio Risk & Benchmark Exposure",
    group: "Portfolio Analytics",
  },
  {
    href: "/portfolios/compare",
    label: "Portfolio Comparison",
    sectionTitle: "Portfolio Allocation Comparison",
    group: "Portfolio Analytics",
  },
  {
    href: "/forecasting",
    label: "Forecast Research",
    sectionTitle: "Five-Day Return Forecast Research",
    group: "Research Models",
  },
  {
    href: "/anomalies",
    label: "Anomalies",
    sectionTitle: "Causal Market Anomalies",
    group: "Research Models",
  },
  {
    href: "/regimes",
    label: "Volatility Regimes",
    sectionTitle: "Volatility Regime Analysis",
    group: "Research Models",
  },
];

const GROUPS: NavItem["group"][] = [
  "Market & Data",
  "Quant Analytics",
  "Portfolio Analytics",
  "Research Models",
];

function isRouteActive(pathname: string, href: string): boolean {
  if (href === "/" || href === "/portfolios") {
    return pathname === href;
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const { readiness, apiReachable, tickers, selectedTicker } = useWorkspace();

  const currentNav =
    NAV_ITEMS.find((item) => isRouteActive(pathname, item.href)) ?? NAV_ITEMS[0];

  const latestDataDate = tickers[0]?.latest_date ?? null;
  const statusBadge = !apiReachable
    ? { label: "API Unreachable", dot: "bg-[var(--negative)]", text: "text-[var(--negative)]" }
    : readiness?.status === "ready"
      ? { label: "DuckDB Ready", dot: "bg-[var(--positive)]", text: "text-[var(--positive)]" }
      : { label: "Degraded", dot: "bg-[var(--warning)]", text: "text-[var(--warning)]" };

  const navContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="border-b border-[var(--border-hairline)] px-4 py-3.5">
          <Link href="/" className="block" onClick={() => setMobileNavOpen(false)}>
            <div className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
              Stock Market Analysis
            </div>
            <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">
              Quantitative Research Platform
            </div>
          </Link>
        </div>

        <nav aria-label="Primary dashboard navigation" className="px-2.5 py-3">
          {GROUPS.map((group) => (
            <div key={group} className="mb-4 last:mb-0">
              <div className="px-2.5 pb-1 text-[11px] font-medium text-[var(--text-muted)]">
                {group}
              </div>
              <ul className="space-y-0.5">
                {NAV_ITEMS.filter((item) => item.group === group).map((item) => {
                  const active = isRouteActive(pathname, item.href);
                  return (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        onClick={() => setMobileNavOpen(false)}
                        aria-current={active ? "page" : undefined}
                        className={`block rounded px-2.5 py-1.5 text-[13px] transition-colors ${
                          active
                            ? "bg-[var(--accent-navy-soft)] font-semibold text-[var(--accent-navy)]"
                            : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        {item.label}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
      </div>

      <div className="border-t border-[var(--border-hairline)] px-4 py-3 text-[11px]">
        <div className="flex items-center gap-1.5 font-medium">
          <span className={`h-2 w-2 rounded-full ${statusBadge.dot}`} />
          <span className={statusBadge.text}>{statusBadge.label}</span>
        </div>
        <div className="mt-1 flex items-center justify-between text-[var(--text-muted)]">
          <span>Active</span>
          <span className="font-mono font-medium text-[var(--text-primary)]">{selectedTicker}</span>
        </div>
        {latestDataDate ? (
          <div className="mt-0.5 flex items-center justify-between text-[var(--text-muted)]">
            <span>Latest bar</span>
            <span className="font-mono tabular-nums">{formatDateShort(latestDataDate)}</span>
          </div>
        ) : null}
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Desktop persistent left sidebar */}
      <aside className="hidden w-56 shrink-0 border-r border-[var(--border-hairline)] bg-[var(--bg-surface)] lg:block">
        <div className="sticky top-0 h-screen overflow-y-auto">{navContent}</div>
      </aside>

      {/* Mobile slide-over navigation */}
      {mobileNavOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/25"
            aria-hidden="true"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative z-10 w-64 border-r border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            <button
              type="button"
              onClick={() => setMobileNavOpen(false)}
              aria-label="Close navigation menu"
              className="absolute right-2.5 top-3 rounded p-1 text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
            >
              <X className="h-4 w-4" />
            </button>
            {navContent}
          </aside>
        </div>
      ) : null}

      {/* Main content area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 items-center justify-between border-b border-[var(--border-hairline)] bg-[var(--bg-surface)] px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              className="rounded border border-[var(--border-hairline)] p-1 text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <h1 className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
              {currentNav?.sectionTitle}
            </h1>
          </div>
          <div className="flex items-center gap-4 text-[11px] text-[var(--text-secondary)]">
            <span className="hidden sm:inline">Research Platform · Non-Advisory</span>
            <span className="inline-flex items-center gap-1.5 font-medium lg:hidden">
              <span className={`h-2 w-2 rounded-full ${statusBadge.dot}`} />
              <span>{statusBadge.label}</span>
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1360px] flex-1 px-4 py-4 lg:px-6 lg:py-5">
          {children}
        </main>
      </div>
    </div>
  );
}
