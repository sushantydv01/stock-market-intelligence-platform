"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { clearApiClientCache, fetchReadiness, fetchTickers } from "@/lib/api/client";
import type {
  PortfolioAnalyzeRequest,
  RebalancingStrategy,
  ReadinessResponse,
  TickerAvailabilityItem,
} from "@/types/api";

const SESSION_TICKER_KEY = "sma_selected_ticker";
const SESSION_PORTFOLIO_KEY = "sma_portfolio_draft_v1";

export interface DraftAllocationRow {
  ticker: string;
  weightPct: string;
}

export interface PortfolioDraft {
  name: string;
  allocations: DraftAllocationRow[];
  initialCapital: string;
  startDate: string;
  endDate: string;
  strategy: RebalancingStrategy;
  benchmark: string;
}

export const DEFAULT_PORTFOLIO_DRAFT: PortfolioDraft = {
  name: "Hypothetical 3-Asset Research Mix",
  allocations: [
    { ticker: "AAPL", weightPct: "40" },
    { ticker: "MSFT", weightPct: "35" },
    { ticker: "SPY", weightPct: "25" },
  ],
  initialCapital: "10000",
  startDate: "",
  endDate: "",
  strategy: "buy_and_hold",
  benchmark: "SPY",
};

export function validateDraftLocal(draft: PortfolioDraft): {
  valid: boolean;
  totalPct: number;
  errors: string[];
  payload: PortfolioAnalyzeRequest | null;
} {
  const errors: string[] = [];
  if (draft.allocations.length === 0) {
    errors.push("Select at least one asset allocation.");
  }

  const seen = new Set<string>();
  let totalPct = 0;
  const parsedAllocations: Array<{ ticker: string; weight: number }> = [];

  for (const row of draft.allocations) {
    const ticker = row.ticker.trim().toUpperCase();
    if (!ticker) {
      errors.push("Every row must specify a ticker.");
      continue;
    }
    if (seen.has(ticker)) {
      errors.push(`Duplicate ticker '${ticker}' is not allowed.`);
    }
    seen.add(ticker);

    const num = Number(row.weightPct);
    if (row.weightPct.trim() === "" || !Number.isFinite(num)) {
      errors.push(`Enter a valid percentage weight for ${ticker}.`);
      continue;
    }
    if (num < 0 || num > 100) {
      errors.push(`Weight for ${ticker} (${num}%) must be between 0% and 100%.`);
    }
    totalPct += num;
    parsedAllocations.push({ ticker, weight: num / 100 });
  }

  if (Math.abs(totalPct - 100) > 0.01) {
    errors.push(
      `Target weights must sum to 100.00% (currently ${totalPct.toFixed(2)}%). Weights are not auto-normalized.`,
    );
  }

  const capitalNum = Number(draft.initialCapital);
  if (!Number.isFinite(capitalNum) || capitalNum <= 0) {
    errors.push("Initial hypothetical capital must be greater than $0.");
  }

  if (draft.startDate && draft.endDate && draft.startDate > draft.endDate) {
    errors.push("Start date must be on or before end date.");
  }

  if (errors.length > 0) {
    return { valid: false, totalPct, errors, payload: null };
  }

  return {
    valid: true,
    totalPct,
    errors: [],
    payload: {
      name: draft.name.trim() || "Hypothetical Portfolio",
      allocations: parsedAllocations,
      initial_capital: capitalNum,
      rebalancing_strategy: draft.strategy,
      start_date: draft.startDate || undefined,
      end_date: draft.endDate || undefined,
      benchmark: draft.benchmark.trim().toUpperCase() || "SPY",
      max_points: 500,
    },
  };
}

interface WorkspaceContextValue {
  tickers: TickerAvailabilityItem[];
  tickersLoading: boolean;
  selectedTicker: string;
  setSelectedTicker: (ticker: string) => void;
  portfolioDraft: PortfolioDraft;
  setPortfolioDraft: (next: PortfolioDraft | ((prev: PortfolioDraft) => PortfolioDraft)) => void;
  resetPortfolioDraft: () => void;
  readiness: ReadinessResponse | null;
  apiReachable: boolean;
  refreshWorkspace: () => void;
  refreshSeq: number;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [tickers, setTickers] = useState<TickerAvailabilityItem[]>([]);
  const [tickersLoading, setTickersLoading] = useState(true);
  const [selectedTicker, setSelectedTickerState] = useState<string>("AAPL");
  const [portfolioDraft, setPortfolioDraftState] =
    useState<PortfolioDraft>(DEFAULT_PORTFOLIO_DRAFT);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [apiReachable, setApiReachable] = useState<boolean>(true);
  const [refreshSeq, setRefreshSeq] = useState<number>(0);

  const loadMetadata = useCallback((signal?: AbortSignal) => {
    let savedTicker: string | null = null;
    let savedDraft: PortfolioDraft | null = null;
    try {
      const candidate = sessionStorage.getItem(SESSION_TICKER_KEY);
      if (candidate && /^[A-Z0-9.\-^=]{1,15}$/.test(candidate)) {
        savedTicker = candidate;
      }
      const rawDraft = sessionStorage.getItem(SESSION_PORTFOLIO_KEY);
      if (rawDraft) {
        const parsed = JSON.parse(rawDraft) as PortfolioDraft;
        if (parsed && Array.isArray(parsed.allocations) && parsed.allocations.length > 0) {
          savedDraft = parsed;
        }
      }
    } catch {
      // sessionStorage unavailable
    }

    Promise.allSettled([fetchTickers({ signal }), fetchReadiness({ signal })]).then(
      ([tickersRes, readyRes]) => {
        if (signal?.aborted) return;

        if (savedDraft) {
          setPortfolioDraftState(savedDraft);
        }

        if (tickersRes.status === "fulfilled") {
          const list = tickersRes.value.tickers;
          setTickers(list);
          setSelectedTickerState((prev) => {
            const preferred = savedTicker ?? prev;
            if (list.some((item) => item.ticker === preferred)) return preferred;
            const first = list[0]?.ticker ?? "AAPL";
            try {
              sessionStorage.setItem(SESSION_TICKER_KEY, first);
            } catch {
              // ignore
            }
            return first;
          });
        } else if (savedTicker) {
          setSelectedTickerState(savedTicker);
        }

        if (readyRes.status === "fulfilled") {
          setReadiness(readyRes.value);
          setApiReachable(readyRes.value.status !== "not_ready");
        } else {
          setReadiness(null);
          setApiReachable(false);
        }
        setTickersLoading(false);
      },
    );
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadMetadata(controller.signal);
    return () => controller.abort();
  }, [loadMetadata]);

  const setSelectedTicker = useCallback((ticker: string) => {
    const cleaned = ticker.trim().toUpperCase();
    setSelectedTickerState(cleaned);
    try {
      sessionStorage.setItem(SESSION_TICKER_KEY, cleaned);
    } catch {
      // ignore
    }
  }, []);

  const setPortfolioDraft = useCallback(
    (next: PortfolioDraft | ((prev: PortfolioDraft) => PortfolioDraft)) => {
      setPortfolioDraftState((prev) => {
        const resolved = typeof next === "function" ? next(prev) : next;
        try {
          sessionStorage.setItem(SESSION_PORTFOLIO_KEY, JSON.stringify(resolved));
        } catch {
          // ignore
        }
        return resolved;
      });
    },
    [],
  );

  const resetPortfolioDraft = useCallback(() => {
    setPortfolioDraftState(DEFAULT_PORTFOLIO_DRAFT);
    try {
      sessionStorage.setItem(SESSION_PORTFOLIO_KEY, JSON.stringify(DEFAULT_PORTFOLIO_DRAFT));
    } catch {
      // ignore
    }
  }, []);

  const refreshWorkspace = useCallback(() => {
    clearApiClientCache();
    setTickersLoading(true);
    setRefreshSeq((s) => s + 1);
    loadMetadata();
  }, [loadMetadata]);

  return (
    <WorkspaceContext.Provider
      value={{
        tickers,
        tickersLoading,
        selectedTicker,
        setSelectedTicker,
        portfolioDraft,
        setPortfolioDraft,
        resetPortfolioDraft,
        readiness,
        apiReachable,
        refreshWorkspace,
        refreshSeq,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used inside WorkspaceProvider.");
  }
  return ctx;
}
