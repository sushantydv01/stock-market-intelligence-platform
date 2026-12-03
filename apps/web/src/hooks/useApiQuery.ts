"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiClientError, clearApiClientCache } from "@/lib/api/client";

export interface ApiQueryState<T> {
  data: T | null;
  loading: boolean;
  error: ApiClientError | null;
  refetch: (bypassCache?: boolean) => void;
}

export function useApiQuery<T>(
  fetcher: (signal: AbortSignal, bypassCache: boolean) => Promise<T>,
  deps: ReadonlyArray<unknown>,
  enabled = true,
): ApiQueryState<T> {
  const depsKey = JSON.stringify(deps);
  const fetcherRef = useRef(fetcher);
  useEffect(() => {
    fetcherRef.current = fetcher;
  }, [fetcher]);

  const [manualNonce, setManualNonce] = useState(0);
  const [resolvedKey, setResolvedKey] = useState<string>("");
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiClientError | null>(null);
  const requestSeq = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const bypassNextRef = useRef(false);

  const activeKey = `${depsKey}:${manualNonce}`;

  useEffect(() => {
    if (!enabled) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++requestSeq.current;
    const shouldBypass = bypassNextRef.current;
    bypassNextRef.current = false;

    fetcherRef
      .current(controller.signal, shouldBypass)
      .then((result) => {
        if (seq === requestSeq.current && !controller.signal.aborted) {
          setData(result);
          setError(null);
          setResolvedKey(activeKey);
        }
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) {
          return;
        }
        if (seq === requestSeq.current) {
          setError(
            err instanceof ApiClientError
              ? err
              : new ApiClientError({
                  message: err instanceof Error ? err.message : "Unexpected frontend error.",
                  status: 0,
                  errorCode: "unexpected_client_error",
                }),
          );
          setResolvedKey(activeKey);
        }
      });

    return () => {
      controller.abort();
    };
  }, [enabled, activeKey]);

  const refetch = useCallback((bypassCache = false) => {
    if (bypassCache) {
      clearApiClientCache();
      bypassNextRef.current = true;
    }
    setManualNonce((n) => n + 1);
  }, []);

  const loading = enabled && resolvedKey !== activeKey;

  return { data, loading, error, refetch };
}
