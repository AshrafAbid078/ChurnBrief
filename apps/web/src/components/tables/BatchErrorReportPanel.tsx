"use client";

import { CloseIcon, DownloadIcon } from "@/components/ui/Icons";
import { PanelSkeleton, StatePanel, formatApiErrorMessage } from "@/components/ui/States";
import { getBatchErrorsCsvUrl } from "@/lib/api/client";
import { useBatchErrors } from "@/lib/api/queries";
import type { ValidationErrorItemSchema } from "@/lib/api/types";
import { formatInteger } from "@/lib/format";
import { BATCH_UI_LABELS } from "@/lib/labels";

interface BatchErrorReportPanelProps {
  batchId: string;
  filename: string;
  initialErrors?: {
    errorCount: number;
    errors: ValidationErrorItemSchema[];
  } | null;
  onClose: () => void;
}

export function BatchErrorReportPanel({
  batchId,
  filename,
  initialErrors,
  onClose,
}: BatchErrorReportPanelProps) {
  const errorsQuery = useBatchErrors(batchId, true);

  const reportErrors = errorsQuery.data?.errors ?? initialErrors?.errors ?? [];
  const totalErrorCount =
    errorsQuery.data?.error_count ?? initialErrors?.errorCount ?? reportErrors.length;
  const resolvedFilename = errorsQuery.data?.filename ?? filename;
  const isInitialLoading = errorsQuery.isLoading && !initialErrors;

  return (
    <section
      aria-label="Validation error report"
      className="overflow-hidden rounded-[10px] border border-[var(--control-border)] bg-[var(--bg-surface)]"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-strong)] bg-[var(--bg-chrome)] px-5 py-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
              Validation Error Report
            </h2>
            <span className="rounded bg-white px-2 py-0.5 font-mono text-xs text-[var(--ink-primary)] ring-1 ring-inset ring-[var(--control-border)]">
              {resolvedFilename}
            </span>
          </div>
          <p className="text-xs text-[var(--ink-primary)]">
            {totalErrorCount > reportErrors.length && reportErrors.length > 0
              ? `Showing first ${formatInteger(reportErrors.length)} of ${formatInteger(totalErrorCount)} validation errors.`
              : `${formatInteger(totalErrorCount)} validation ${totalErrorCount === 1 ? "error" : "errors"} found.`}{" "}
            {BATCH_UI_LABELS.noCustomersPersisted}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={getBatchErrorsCsvUrl(batchId)}
            download={`batch-${batchId}-errors.csv`}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-[6px] border border-[var(--control-border)] bg-white px-3 text-xs font-semibold text-[var(--ink-primary)] transition-colors duration-150 hover:bg-[var(--bg-hover)]"
          >
            <DownloadIcon className="h-4 w-4 shrink-0" />
            <span>Download errors CSV</span>
          </a>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close validation error report"
            className="workspace-button inline-flex min-h-11 items-center gap-1.5 rounded-[6px] border border-[var(--border-strong)] bg-white px-3 text-xs font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]"
          >
            <CloseIcon className="h-3.5 w-3.5 shrink-0" />
            <span>Close</span>
          </button>
        </div>
      </div>

      {isInitialLoading ? (
        <div className="p-5">
          <PanelSkeleton height="h-44" />
        </div>
      ) : errorsQuery.isError && !initialErrors ? (
        <div className="p-5">
          {(() => {
            const parsed = formatApiErrorMessage(errorsQuery.error);
            return (
              <StatePanel
                variant="error"
                title={parsed.title}
                description={parsed.description}
                onRetry={() => void errorsQuery.refetch()}
              />
            );
          })()}
        </div>
      ) : reportErrors.length === 0 ? (
        <p className="px-5 py-6 text-sm text-[var(--ink-muted)]">
          No row-level validation errors were recorded for this batch.
        </p>
      ) : (
        <div
          className="data-table-scroll max-h-96 overflow-y-auto"
          role="region"
          aria-label="Validation error rows"
          tabIndex={0}
        >
          <table className="w-full min-w-[360px] border-collapse text-left text-sm">
            <thead className="sticky top-0 z-10">
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                <th scope="col" className="w-16 px-3 py-2.5 text-right sm:px-4">
                  Row
                </th>
                <th scope="col" className="w-36 px-3 py-2.5 sm:px-4">
                  Column
                </th>
                <th scope="col" className="px-3 py-2.5 sm:px-4">
                  Validation error
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {reportErrors.map((err, index) => (
                <tr
                  key={`${err.row ?? "file"}-${err.column}-${index}`}
                  className="hover:bg-[var(--bg-hover)]"
                >
                  <td className="px-3 py-2.5 text-right font-mono text-xs tabular-nums text-[var(--ink-secondary)] sm:px-4">
                    {err.row === null ? "File" : formatInteger(err.row)}
                  </td>
                  <td className="px-3 py-2.5 font-mono text-xs font-medium text-[var(--ink-primary)] sm:px-4">
                    {err.column}
                  </td>
                  <td className="px-3 py-2.5 text-xs text-[var(--ink-secondary)] sm:px-4">
                    {err.message}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
