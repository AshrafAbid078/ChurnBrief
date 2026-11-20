import type { ReactNode } from "react";
import { ApiRequestError } from "@/lib/api/client";

export function KpiRowSkeleton() {
  return (
    <div
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
      aria-label="Loading summary metrics"
    >
      {[0, 1, 2, 3].map((idx) => (
        <div
          key={idx}
          className="h-28 animate-pulse rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
        >
          <div className="h-3 w-28 rounded bg-[var(--bg-chrome)]" />
          <div className="mt-4 h-7 w-24 rounded bg-[var(--bg-chrome)]" />
          <div className="mt-3 h-3 w-40 rounded bg-[var(--bg-chrome)]" />
        </div>
      ))}
    </div>
  );
}

export function PanelSkeleton({ height = "h-72" }: { height?: string }) {
  return (
    <div
      className={`${height} w-full animate-pulse rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5`}
      aria-label="Loading panel"
    >
      <div className="h-4 w-48 rounded bg-[var(--bg-chrome)]" />
      <div className="mt-4 h-4/5 rounded bg-[var(--bg-chrome)]" />
    </div>
  );
}

interface StatePanelProps {
  variant: "empty" | "error" | "unavailable";
  title: string;
  description: string;
  action?: ReactNode;
  onRetry?: () => void;
}

export function StatePanel({
  variant,
  title,
  description,
  action,
  onRetry,
}: StatePanelProps) {
  const styles =
    variant === "error"
      ? "border-[#fca5a5] bg-[#fef2f2]"
      : variant === "unavailable"
        ? "border-[#fcd34d] bg-[#fffbeb]"
        : "border-[var(--border-strong)] bg-[var(--bg-surface)]";

  const titleColor =
    variant === "error"
      ? "text-[#991b1b]"
      : variant === "unavailable"
        ? "text-[#92400e]"
        : "text-[var(--ink-primary)]";

  return (
    <section
      role={variant === "error" ? "alert" : "status"}
      className={`rounded-[10px] border p-6 ${styles}`}
    >
      <h2 className={`text-base font-semibold ${titleColor}`}>{title}</h2>
      <p className="mt-1.5 max-w-[70ch] text-sm text-[var(--ink-secondary)]">
        {description}
      </p>
      {(onRetry || action) && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-1.5 text-sm font-medium text-[var(--ink-primary)] transition-colors duration-150 hover:bg-[var(--bg-hover)]"
            >
              Retry
            </button>
          )}
          {action}
        </div>
      )}
    </section>
  );
}

export function formatApiErrorMessage(err: unknown): {
  title: string;
  description: string;
  isModelMismatch: boolean;
} {
  if (err instanceof ApiRequestError) {
    if (err.code === "MODEL_VERSION_MISMATCH") {
      return {
        title: "Pinned model version unavailable",
        description: `${err.message} Restore or promote the matching model bundle and restart the API before retrying.`,
        isModelMismatch: true,
      };
    }
    if (err.status === 503 || err.code === "MODEL_UNAVAILABLE") {
      return {
        title: "Model service temporarily unavailable",
        description: err.message,
        isModelMismatch: true,
      };
    }
    if (err.code === "CSRF_FAILED") {
      return {
        title: "Security verification failed (CSRF)",
        description:
          "Your security token could not be verified. Refresh the page or sign in again before retrying this write action.",
        isModelMismatch: false,
      };
    }
    if (err.status === 403 || err.code === "FORBIDDEN") {
      return {
        title: "Permission required",
        description: err.message,
        isModelMismatch: false,
      };
    }
    if (err.status === 409 || err.code === "CONFLICT") {
      return {
        title: "Action conflicts with current state",
        description: err.message,
        isModelMismatch: false,
      };
    }
    return {
      title: `Request failed (${err.code})`,
      description: err.message,
      isModelMismatch: false,
    };
  }
  return {
    title: "Unexpected error",
    description:
      err instanceof Error
        ? err.message
        : "An unexpected problem occurred while loading data.",
    isModelMismatch: false,
  };
}
