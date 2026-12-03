"use client";

import React from "react";
import { AlertTriangle, Info, RefreshCw } from "lucide-react";
import type { ApiClientError } from "@/lib/api/client";

export function LoadingPanel({
  label = "Loading market analytics...",
  heightClass = "h-48",
}: {
  label?: string;
  heightClass?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex ${heightClass} w-full flex-col items-center justify-center rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-4 text-center`}
    >
      <div className="h-4 w-4 animate-spin rounded-full border-2 border-[var(--border-strong)] border-t-[var(--accent-navy)]" />
      <p className="mt-2.5 text-xs font-medium text-[var(--text-secondary)]">{label}</p>
    </div>
  );
}

export function ErrorPanel({
  error,
  onRetry,
  title,
}: {
  error: ApiClientError | Error | string;
  onRetry?: () => void;
  title?: string;
}) {
  const isApiErr = typeof error !== "string" && "isStorageUnavailable" in error;
  const message = typeof error === "string" ? error : error.message;
  const statusLabel = isApiErr
    ? error.isStorageUnavailable
      ? "Storage Unavailable (503)"
      : error.isNetworkError
        ? "Backend Unreachable"
        : `API Error (${error.status})`
    : "Request Error";

  return (
    <div
      role="alert"
      className="flex flex-col justify-between gap-3 rounded border border-[#e7b9b5] bg-[var(--negative-soft)] p-4 sm:flex-row sm:items-center"
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--negative)]" />
        <div>
          <p className="text-xs font-semibold text-[var(--negative)]">
            {title ?? statusLabel}
          </p>
          <p className="mt-0.5 text-xs text-[var(--text-primary)]">{message}</p>
          {isApiErr && error.requestId ? (
            <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
              Request ID: {error.requestId}
            </p>
          ) : null}
        </div>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center gap-1.5 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function EmptyPanel({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-4 py-8 text-center">
      <p className="text-sm font-medium text-[var(--text-primary)]">{title}</p>
      <p className="mt-1 text-xs text-[var(--text-secondary)]">{description}</p>
    </div>
  );
}

export function NoticeStrip({
  tone = "neutral",
  title,
  body,
}: {
  tone?: "neutral" | "warning";
  title?: string;
  body: string;
}) {
  const toneClasses =
    tone === "warning"
      ? "border-[#e6c999] bg-[var(--warning-soft)] text-[var(--text-primary)]"
      : "border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]";

  return (
    <div className={`flex items-start gap-2 rounded border px-3 py-2 text-xs ${toneClasses}`}>
      <Info
        className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${
          tone === "warning" ? "text-[var(--warning)]" : "text-[var(--accent-navy)]"
        }`}
      />
      <div>
        {title ? <span className="font-semibold text-[var(--text-primary)]">{title}: </span> : null}
        <span>{body}</span>
      </div>
    </div>
  );
}
