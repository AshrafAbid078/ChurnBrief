"use client";

import Link from "next/link";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  BatchUploadPanel,
  type ValidationFailureSummary,
} from "@/components/forms/BatchUploadPanel";
import { BatchErrorReportPanel } from "@/components/tables/BatchErrorReportPanel";
import { BatchStatusBadge } from "@/components/ui/Badges";
import { DownloadIcon, RefreshIcon } from "@/components/ui/Icons";
import {
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import { getBatchErrorsCsvUrl } from "@/lib/api/client";
import {
  isBatchActive,
  useBatches,
  useCurrentUser,
  useRetryBatchMutation,
} from "@/lib/api/queries";
import type {
  BatchItemResponse,
  BatchUploadResponse,
  ValidationErrorItemSchema,
} from "@/lib/api/types";
import { formatDateTime, formatInteger } from "@/lib/format";
import { BATCH_UI_LABELS } from "@/lib/labels";

const PAGE_SIZE = 50;
const QUEUED_DELAY_THRESHOLD_MS = 60_000;

interface SelectedErrorReport {
  batchId: string;
  filename: string;
  initialErrors?: {
    errorCount: number;
    errors: ValidationErrorItemSchema[];
  } | null;
}

type RetryFeedback =
  | { kind: "idle" }
  | { kind: "queued"; filename: string; modelVersion: string | null }
  | { kind: "delayed"; filename: string; notice: string }
  | { kind: "error"; title: string; description: string; isModelMismatch: boolean };

function isQueuedLong(batch: BatchItemResponse, referenceNowMs: number): boolean {
  if (batch.status !== "queued" || referenceNowMs <= 0) {
    return false;
  }
  const createdMs = Date.parse(batch.created_at);
  if (Number.isNaN(createdMs)) {
    return false;
  }
  return referenceNowMs - createdMs >= QUEUED_DELAY_THRESHOLD_MS;
}

function getBatchProgress(batch: BatchItemResponse): {
  primary: string;
  secondary: string | null;
  percent: number | null;
} {
  if (batch.status === "validation_failed") {
    return {
      primary: "0 rows persisted",
      secondary: `${formatInteger(batch.error_count)} validation ${batch.error_count === 1 ? "error" : "errors"}`,
      percent: null,
    };
  }

  const totalRows = batch.row_count ?? 0;
  const scoredRows = batch.scored_count;
  const percent =
    totalRows > 0
      ? Math.min(100, Math.round((scoredRows / totalRows) * 100))
      : batch.status === "completed"
        ? 100
        : 0;

  if (batch.status === "queued") {
    return {
      primary: `0 / ${formatInteger(batch.row_count)}`,
      secondary: "Waiting for worker",
      percent: 0,
    };
  }

  if (batch.status === "scoring") {
    return {
      primary: `${formatInteger(scoredRows)} / ${formatInteger(batch.row_count)}`,
      secondary: `${percent}% scored`,
      percent,
    };
  }

  if (batch.status === "completed") {
    return {
      primary: `${formatInteger(scoredRows)} / ${formatInteger(batch.row_count)}`,
      secondary: "100% scored",
      percent: 100,
    };
  }

  return {
    primary: `${formatInteger(scoredRows)} / ${formatInteger(batch.row_count)}`,
    secondary:
      scoredRows > 0
        ? "Partial predictions retained"
        : "No predictions committed",
    percent: null,
  };
}

export default function BatchesPage() {
  const [page, setPage] = useState(1);
  const [selectedErrorReport, setSelectedErrorReport] =
    useState<SelectedErrorReport | null>(null);
  const [delayedNotices, setDelayedNotices] = useState<Record<string, string>>(
    {}
  );
  const [retryingBatchId, setRetryingBatchId] = useState<string | null>(null);
  const [retryFeedback, setRetryFeedback] = useState<RetryFeedback>({
    kind: "idle",
  });

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatches(page, PAGE_SIZE, userQuery.isSuccess, {
    pollActive: true,
  });
  const retryMutation = useRetryBatchMutation();

  const role = userQuery.data?.role ?? "manager";
  const isAnalyst = role === "analyst";
  const items = batchesQuery.data?.items ?? [];
  const totalBatches = batchesQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(totalBatches / PAGE_SIZE));
  const hasActiveBatches = items.some((batch) => isBatchActive(batch.status));
  const referenceNowMs = batchesQuery.dataUpdatedAt;

  const delayedQueuedBatches = items.filter(
    (batch) =>
      batch.status === "queued" &&
      (Boolean(delayedNotices[batch.id]) || isQueuedLong(batch, referenceNowMs))
  );

  function handleUploadQueued(response: BatchUploadResponse) {
    setPage(1);
    setSelectedErrorReport(null);
    setRetryFeedback({ kind: "idle" });
    if (!response.dispatched) {
      setDelayedNotices((prev) => ({
        ...prev,
        [response.batch_id]:
          response.notice ?? BATCH_UI_LABELS.brokerDelayFallback,
      }));
    }
  }

  function handleValidationFailed(summary: ValidationFailureSummary) {
    setPage(1);
    setRetryFeedback({ kind: "idle" });
    setSelectedErrorReport({
      batchId: summary.batchId,
      filename: summary.filename,
      initialErrors: {
        errorCount: summary.errorCount,
        errors: summary.errors,
      },
    });
  }

  function handleToggleErrors(batch: BatchItemResponse) {
    if (selectedErrorReport?.batchId === batch.id) {
      setSelectedErrorReport(null);
      return;
    }
    setSelectedErrorReport({
      batchId: batch.id,
      filename: batch.filename,
      initialErrors: null,
    });
  }

  function handleRetryBatch(batch: BatchItemResponse) {
    if (!isAnalyst || retryMutation.isPending) {
      return;
    }
    setRetryingBatchId(batch.id);
    setRetryFeedback({ kind: "idle" });

    retryMutation.mutate(batch.id, {
      onSuccess: (response) => {
        setRetryingBatchId(null);
        if (response.dispatched) {
          setRetryFeedback({
            kind: "queued",
            filename: response.filename,
            modelVersion: response.model_version,
          });
        } else {
          const notice = response.notice ?? BATCH_UI_LABELS.brokerDelayFallback;
          setDelayedNotices((prev) => ({ ...prev, [response.batch_id]: notice }));
          setRetryFeedback({
            kind: "delayed",
            filename: response.filename,
            notice,
          });
        }
      },
      onError: (error) => {
        setRetryingBatchId(null);
        const parsed = formatApiErrorMessage(error);
        setRetryFeedback({
          kind: "error",
          title: parsed.title,
          description: parsed.description,
          isModelMismatch: parsed.isModelMismatch,
        });
      },
    });
  }

  return (
    <AppShell
      title="Uploaded Batches"
      subtitle="Upload a customer CSV, check for errors, and open the dashboard when scoring finishes."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {hasActiveBatches && (
            <span
              role="status"
              className="inline-flex min-h-11 items-center gap-2 rounded-[6px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-3 text-xs font-medium text-[var(--accent-primary)]"
            >
              <span
                className="h-2 w-2 rounded-full bg-[var(--ink-primary)]"
                aria-hidden="true"
              />
              <span>{BATCH_UI_LABELS.pollingActive}</span>
            </span>
          )}
          <button
            type="button"
            onClick={() => void batchesQuery.refetch()}
            disabled={batchesQuery.isFetching}
            className="workspace-button inline-flex min-h-11 items-center gap-1.5 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-60"
          >
            <RefreshIcon className="h-4 w-4 shrink-0" />
            <span>{batchesQuery.isFetching ? "Refreshing..." : "Refresh"}</span>
          </button>
        </div>
      }
    >
      <div className="space-y-6">
        {userQuery.data && (
          <BatchUploadPanel
            role={userQuery.data.role}
            liveBatches={items}
            onUploadQueued={handleUploadQueued}
            onValidationFailed={handleValidationFailed}
          />
        )}

        {isAnalyst && selectedErrorReport && (
          <BatchErrorReportPanel
            key={selectedErrorReport.batchId}
            batchId={selectedErrorReport.batchId}
            filename={selectedErrorReport.filename}
            initialErrors={selectedErrorReport.initialErrors}
            onClose={() => setSelectedErrorReport(null)}
          />
        )}

        {retryFeedback.kind === "queued" && (
          <div
            role="status"
            className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-5 py-3.5 text-sm text-[var(--ink-primary)]"
          >
            <p className="font-semibold">
              Retry queued for {retryFeedback.filename}
            </p>
            <p className="mt-0.5 text-xs">
              Re-queued under original pinned model{" "}
              <span className="font-mono">
                {retryFeedback.modelVersion ?? "pinned"}
              </span>
              . Existing predictions are preserved and upserted idempotently.
            </p>
          </div>
        )}

        {retryFeedback.kind === "delayed" && (
          <div
            role="status"
            className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-5 py-3.5 text-sm text-[var(--ink-secondary)]"
          >
            <p className="font-semibold">
              Retry queued with processing delay: {retryFeedback.filename}
            </p>
            <p className="mt-0.5 text-xs">{retryFeedback.notice}</p>
          </div>
        )}

        {retryFeedback.kind === "error" && (
          <StatePanel
            variant={retryFeedback.isModelMismatch ? "unavailable" : "error"}
            title={retryFeedback.title}
            description={retryFeedback.description}
          />
        )}

        {delayedQueuedBatches.length > 0 && (
          <section
            role="status"
            aria-label="Queue processing delay notice"
            className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-5 py-4 text-sm text-[var(--ink-secondary)]"
          >
            <p className="font-semibold">
              Processing delay detected ({formatInteger(delayedQueuedBatches.length)}{" "}
              queued {delayedQueuedBatches.length === 1 ? "batch" : "batches"})
            </p>
            <p className="mt-1 max-w-[76ch] text-xs leading-relaxed">
              {delayedNotices[delayedQueuedBatches[0].id] ??
                BATCH_UI_LABELS.queuedDelayNotice}
            </p>
          </section>
        )}

        {batchesQuery.isLoading ? (
          <PanelSkeleton />
        ) : batchesQuery.isError ? (
          (() => {
            const parsed = formatApiErrorMessage(batchesQuery.error);
            return (
              <StatePanel
                variant={parsed.isModelMismatch ? "unavailable" : "error"}
                title={parsed.title}
                description={parsed.description}
                onRetry={() => void batchesQuery.refetch()}
              />
            );
          })()
        ) : items.length === 0 ? (
          <StatePanel
            variant="empty"
            title="No batches uploaded yet"
            description={
              isAnalyst
                ? "Download the strict Telco CSV template above and upload a CSV snapshot, or load the initial 7,043-row demo batch with python scripts/run.py load-demo."
                : "No customer CSV batches have been uploaded yet. An Analyst must upload a CSV snapshot before completed dashboards become available."
            }
          />
        ) : (
          <section
            aria-label="Uploaded batches list"
            className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-5 py-3 text-xs text-[var(--ink-secondary)]">
              <span className="font-medium tabular-nums">
                {formatInteger(totalBatches)} batch
                {totalBatches === 1 ? "" : "es"} recorded
              </span>
              <span>
                {hasActiveBatches
                  ? "Automatic status polling stops once all active batches reach a terminal state."
                  : "All listed batches are in terminal states; polling is paused."}
              </span>
            </div>

            <div
              className="data-table-scroll"
              role="region"
              aria-label="Uploaded batches table"
              tabIndex={0}
            >
              <table className="w-full min-w-[820px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs font-semibold text-[var(--ink-muted)]">
                    <th scope="col" className="px-4 py-3">
                      Batch File
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Status
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Progress
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Pinned Model
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Uploaded
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {items.map((batch) => {
                    const progress = getBatchProgress(batch);
                    const batchDelayedNotice =
                      batch.status === "queued"
                        ? delayedNotices[batch.id] ??
                          (isQueuedLong(batch, referenceNowMs)
                            ? "Queued over 60s — awaiting worker or reconciliation."
                            : null)
                        : null;
                    const isErrorPanelOpen =
                      selectedErrorReport?.batchId === batch.id;
                    const isRetryingThisRow = retryingBatchId === batch.id;

                    return (
                      <tr
                        key={batch.id}
                        className="align-top transition-colors duration-150 hover:bg-[var(--bg-hover)]"
                      >
                        <td className="px-4 py-3.5">
                          <div className="font-medium text-[var(--ink-primary)]">
                            {batch.filename}
                          </div>
                          {batch.status === "failed" &&
                            (batch.error_code || batch.error_message) && (
                              <p className="mt-1 max-w-[38ch] text-xs text-[var(--ink-primary)]">
                                {batch.error_code ? (
                                  <span className="font-mono font-semibold">
                                    {batch.error_code}:{" "}
                                  </span>
                                ) : null}
                                {batch.error_message ??
                                  "Scoring failed. Retry when the service is ready."}
                              </p>
                            )}
                          {batchDelayedNotice && (
                            <p className="mt-1 max-w-[38ch] text-xs font-medium text-[var(--ink-secondary)]">
                              {batchDelayedNotice}
                            </p>
                          )}
                        </td>

                        <td className="px-4 py-3.5">
                          <div className="flex flex-col items-start gap-1">
                            <BatchStatusBadge status={batch.status} />
                            {batch.scoring_attempt > 1 && (
                              <span className="font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                                Attempt {formatInteger(batch.scoring_attempt)}
                              </span>
                            )}
                          </div>
                        </td>

                        <td className="px-4 py-3.5">
                          <div className="min-w-[140px] space-y-1">
                            <div className="text-xs font-medium tabular-nums text-[var(--ink-primary)]">
                              {progress.primary}
                            </div>
                            {batch.status === "scoring" &&
                              progress.percent !== null && (
                                <div
                                  role="progressbar"
                                  aria-label={`Scoring progress for ${batch.filename}`}
                                  aria-valuemin={0}
                                  aria-valuemax={100}
                                  aria-valuenow={progress.percent}
                                  className="h-1.5 w-32 overflow-hidden rounded-full bg-[var(--bg-chrome)]"
                                >
                                  <div
                                    style={{ width: `${progress.percent}%` }}
                                    className="h-full rounded-full bg-[var(--accent-primary)] transition-[width] duration-150"
                                  />
                                </div>
                              )}
                            {progress.secondary && (
                              <div className="text-xs tabular-nums text-[var(--ink-muted)]">
                                {progress.secondary}
                              </div>
                            )}
                          </div>
                        </td>

                        <td className="px-4 py-3.5 font-mono text-xs text-[var(--ink-secondary)]">
                          {batch.model_version ?? "—"}
                        </td>

                        <td className="px-4 py-3.5 whitespace-nowrap text-xs tabular-nums text-[var(--ink-muted)]">
                          {formatDateTime(batch.created_at)}
                        </td>

                        <td className="px-4 py-3.5">
                          <div className="flex flex-wrap items-center justify-end gap-2 sm:flex-nowrap">
                            {batch.status === "completed" ? (
                              <Link
                                href={`/dashboard?batch_id=${batch.id}`}
                                className="inline-flex min-h-11 items-center whitespace-nowrap rounded-[6px] bg-[var(--accent-primary)] px-3 text-xs font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)]"
                              >
                                Open dashboard
                              </Link>
                            ) : (
                              <button
                                type="button"
                                disabled
                                title={BATCH_UI_LABELS.dashboardDisabledHint}
                                className="inline-flex min-h-11 cursor-not-allowed items-center whitespace-nowrap rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-3 text-xs font-medium text-[var(--ink-muted)] opacity-75"
                              >
                                Open dashboard
                              </button>
                            )}

                            {isAnalyst && batch.status === "validation_failed" && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => handleToggleErrors(batch)}
                                  aria-expanded={isErrorPanelOpen}
                                  className="inline-flex min-h-11 items-center whitespace-nowrap rounded-[6px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-3 text-xs font-semibold text-[var(--ink-primary)] transition-colors duration-150 hover:bg-[var(--bg-hover)]"
                                >
                                  {isErrorPanelOpen ? "Hide errors" : "View errors"}
                                </button>
                                <a
                                  href={getBatchErrorsCsvUrl(batch.id)}
                                  download={`batch-${batch.id}-errors.csv`}
                                  className="workspace-button inline-flex min-h-11 items-center gap-1 whitespace-nowrap rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]"
                                >
                                  <DownloadIcon className="h-3.5 w-3.5 shrink-0" />
                                  <span>Errors CSV</span>
                                </a>
                              </>
                            )}

                            {isAnalyst && batch.status === "failed" && (
                              <button
                                type="button"
                                onClick={() => handleRetryBatch(batch)}
                                disabled={retryMutation.isPending}
                                className="inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-[6px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-3 text-xs font-semibold text-[var(--ink-primary)] transition-colors duration-150 hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-60"
                              >
                                <RefreshIcon className="h-3.5 w-3.5 shrink-0" />
                                <span>
                                  {isRetryingThisRow
                                    ? "Retrying..."
                                    : "Retry scoring"}
                                </span>
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div className="flex items-center justify-between gap-3 border-t border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-5 py-3 text-xs text-[var(--ink-secondary)]">
                <span className="tabular-nums">
                  Page {formatInteger(page)} of {formatInteger(totalPages)}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page <= 1}
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page >= totalPages}
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </section>
        )}
      </div>
    </AppShell>
  );
}
