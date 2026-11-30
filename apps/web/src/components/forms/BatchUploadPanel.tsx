"use client";

import { useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { DownloadIcon, UploadIcon } from "@/components/ui/Icons";
import { formatApiErrorMessage } from "@/components/ui/States";
import {
  ApiRequestError,
  extractValidationErrorDetails,
  getBatchTemplateUrl,
} from "@/lib/api/client";
import { usePreviewBatchMutation, useUploadBatchMutation } from "@/lib/api/queries";
import type {
  BatchItemResponse,
  BatchPreviewResponse,
  BatchUploadResponse,
  UserRole,
  ValidationErrorItemSchema,
} from "@/lib/api/types";
import { formatDateTime, formatFileSize, formatInteger } from "@/lib/format";
import { BATCH_UI_LABELS } from "@/lib/labels";

const MAX_CLIENT_UPLOAD_BYTES = 20 * 1024 * 1024;

export interface ValidationFailureSummary {
  batchId: string;
  filename: string;
  errorCount: number;
  errors: ValidationErrorItemSchema[];
}

interface BatchUploadPanelProps {
  role: UserRole;
  liveBatches?: BatchItemResponse[];
  onUploadQueued: (response: BatchUploadResponse) => void;
  onValidationFailed: (summary: ValidationFailureSummary) => void;
}

type FeedbackState =
  | { kind: "idle" }
  | { kind: "queued"; response: BatchUploadResponse }
  | { kind: "delayed"; response: BatchUploadResponse }
  | { kind: "validation_failed"; filename: string; errorCount: number }
  | { kind: "error"; title: string; description: string };

export function BatchUploadPanel({
  role,
  liveBatches,
  onUploadQueued,
  onValidationFailed,
}: BatchUploadPanelProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadPercent, setUploadPercent] = useState(0);
  const [clientWarning, setClientWarning] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<FeedbackState>({ kind: "idle" });
  const [previewData, setPreviewData] = useState<BatchPreviewResponse | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [mappingDirty, setMappingDirty] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const uploadMutation = useUploadBatchMutation();
  const previewMutation = usePreviewBatchMutation();

  if (role !== "analyst") {
    return (
      <section
        aria-label="Batch upload access"
        className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
              Batch Upload (Analyst Only)
            </h2>
            <p className="max-w-[70ch] text-sm text-[var(--ink-secondary)]">
              {BATCH_UI_LABELS.managerReadOnlyNotice}
            </p>
          </div>
          <a
            href={getBatchTemplateUrl()}
            download="churnbrief-telco-template.csv"
            className="workspace-button inline-flex min-h-11 items-center gap-2 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
          >
            <DownloadIcon className="h-4 w-4 shrink-0" />
            <span>Download CSV template</span>
          </a>
        </div>
      </section>
    );
  }

  function validatePickedFile(file: File | null): string | null {
    if (!file) {
      return null;
    }
    if (!file.name.toLowerCase().endsWith(".csv")) {
      return "Only .csv files matching the strict Telco schema are accepted.";
    }
    if (file.size === 0) {
      return "Selected CSV file is empty.";
    }
    if (file.size > MAX_CLIENT_UPLOAD_BYTES) {
      return `File exceeds the 20 MB upload cap (${formatFileSize(file.size)} selected).`;
    }
    return null;
  }

  function selectFile(file: File | null) {
    setFeedback({ kind: "idle" });
    setUploadPercent(0);
    setPreviewData(null);
    setColumnMapping({});
    setMappingDirty(false);
    setPreviewError(null);
    if (!file) {
      setSelectedFile(null);
      setClientWarning(null);
      return;
    }
    const warning = validatePickedFile(file);
    setClientWarning(warning);
    setSelectedFile(file);
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    selectFile(file);
  }

  function handleDragOver(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    if (!uploadMutation.isPending) {
      setIsDragging(true);
    }
  }

  function handleDragLeave(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setIsDragging(false);
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setIsDragging(false);
    if (uploadMutation.isPending) {
      return;
    }
    const dropped = event.dataTransfer.files?.[0] ?? null;
    selectFile(dropped);
  }

  function clearSelectedFile() {
    setSelectedFile(null);
    setClientWarning(null);
    setUploadPercent(0);
    setPreviewData(null);
    setColumnMapping({});
    setMappingDirty(false);
    setPreviewError(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  function handleRunPreview(explicitMapping?: Record<string, string>) {
    if (!selectedFile || previewMutation.isPending || uploadMutation.isPending) {
      return;
    }
    const warning = validatePickedFile(selectedFile);
    if (warning) {
      setClientWarning(warning);
      return;
    }
    setPreviewError(null);
    setFeedback({ kind: "idle" });
    previewMutation.mutate(
      { file: selectedFile, columnMapping: explicitMapping },
      {
        onSuccess: (result) => {
          setPreviewData(result);
          setColumnMapping(result.applied_mapping);
          setMappingDirty(false);
        },
        onError: (err) => {
          setPreviewError(formatApiErrorMessage(err).description);
        },
      }
    );
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile || uploadMutation.isPending) {
      return;
    }
    const warning = validatePickedFile(selectedFile);
    if (warning) {
      setClientWarning(warning);
      return;
    }

    const submittedFilename = selectedFile.name;
    setClientWarning(null);
    setFeedback({ kind: "idle" });
    setUploadPercent(1);

    const activeMapping =
      previewData && Object.keys(columnMapping).length > 0
        ? columnMapping
        : undefined;

    uploadMutation.mutate(
      {
        file: selectedFile,
        columnMapping: activeMapping,
        onProgress: (progress) => {
          setUploadPercent(Math.max(1, progress.percent));
        },
      },
      {
        onSuccess: (response) => {
          setUploadPercent(100);
          clearSelectedFile();
          setFeedback(
            response.dispatched
              ? { kind: "queued", response }
              : { kind: "delayed", response }
          );
          onUploadQueued(response);
        },
        onError: (error) => {
          setUploadPercent(0);
          if (error instanceof ApiRequestError && error.status === 422) {
            const details = extractValidationErrorDetails(error.details);
            if (details?.batch_id) {
              const errorCount =
                details.error_count ?? details.errors?.length ?? 1;
              setFeedback({
                kind: "validation_failed",
                filename: submittedFilename,
                errorCount,
              });
              onValidationFailed({
                batchId: details.batch_id,
                filename: submittedFilename,
                errorCount,
                errors: details.errors ?? [],
              });
              clearSelectedFile();
              return;
            }
          }
          const parsed = formatApiErrorMessage(error);
          setFeedback({
            kind: "error",
            title: parsed.title,
            description: parsed.description,
          });
        },
      }
    );
  }

  const isUploading = uploadMutation.isPending;

  return (
    <section
      aria-label="Upload CSV batch"
      className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            Upload Customer CSV Batch
          </h2>
          <p className="mt-1 max-w-[74ch] text-xs leading-relaxed text-[var(--ink-muted)]">
            {BATCH_UI_LABELS.uploadLimitsHint}
          </p>
        </div>
        <a
          href={getBatchTemplateUrl()}
          download="churnbrief-telco-template.csv"
          className="workspace-button inline-flex min-h-11 items-center gap-2 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
        >
          <DownloadIcon className="h-4 w-4 shrink-0" />
          <span>Download CSV template</span>
        </a>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 space-y-4">
        <div className="space-y-2">
          <input
            ref={fileInputRef}
            id="batch-csv-input"
            name="file"
            type="file"
            accept=".csv,text/csv"
            onChange={handleFileChange}
            disabled={isUploading}
            className="sr-only"
          />
          <label
            htmlFor="batch-csv-input"
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`flex min-h-[112px] cursor-pointer flex-col items-center justify-center rounded-[8px] border border-dashed px-4 py-5 text-center transition-colors duration-150 focus-within:ring-2 focus-within:ring-[var(--accent-primary)] ${
              isUploading
                ? "cursor-not-allowed border-[var(--border-subtle)] bg-[var(--bg-chrome)] opacity-75"
                : isDragging
                  ? "border-[var(--accent-primary)] bg-[var(--accent-soft)]"
                  : "border-[var(--border-strong)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)]"
            }`}
          >
            <UploadIcon className="h-5 w-5 text-[var(--ink-secondary)]" />
            {selectedFile ? (
              <div className="mt-2 space-y-0.5">
                <p className="break-all text-sm font-semibold text-[var(--ink-primary)]">
                  {selectedFile.name}
                </p>
                <p className="text-xs tabular-nums text-[var(--ink-muted)]">
                  {formatFileSize(selectedFile.size)} · Click to choose a different CSV
                </p>
              </div>
            ) : (
              <div className="mt-2 space-y-0.5">
                <p className="text-sm font-medium text-[var(--ink-primary)]">
                  Choose a Telco CSV file or drag and drop it here
                </p>
                <p className="text-xs text-[var(--ink-muted)]">
                  UTF-8 CSV with the 20 required template columns (optional Churn column supported)
                </p>
              </div>
            )}
          </label>
        </div>

        {clientWarning && (
          <div
            role="alert"
            className="rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
          >
            {clientWarning}
          </div>
        )}

        {isUploading && (
          <div className="space-y-2 rounded-[8px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-4 py-3">
            <div className="flex items-center justify-between gap-2 text-xs font-medium text-[var(--accent-primary)]">
              <span>
                {uploadPercent < 100
                  ? `Uploading ${selectedFile?.name ?? "CSV"}...`
                  : "Validating CSV schema and queueing customer rows..."}
              </span>
              <span className="tabular-nums">{uploadPercent}%</span>
            </div>
            <div
              role="progressbar"
              aria-label="CSV upload progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={uploadPercent}
              className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-hover)]"
            >
              <div
                style={{ width: `${uploadPercent}%` }}
                className="h-full rounded-full bg-[var(--accent-primary)] transition-[width] duration-150"
              />
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={
              !selectedFile ||
              Boolean(clientWarning) ||
              isUploading ||
              previewMutation.isPending
            }
            onClick={() => handleRunPreview(previewData ? columnMapping : undefined)}
            className="workspace-button inline-flex min-h-11 items-center justify-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 text-sm font-semibold text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {previewMutation.isPending
              ? "Previewing..."
              : previewData
                ? "Re-run preview with mapping"
                : "Preview & map columns"}
          </button>

          <button
            type="submit"
            disabled={!selectedFile || Boolean(clientWarning) || isUploading}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <UploadIcon className="h-4 w-4 shrink-0" />
            <span>
              {isUploading
                ? "Uploading..."
                : previewData
                  ? "Submit mapped CSV for scoring"
                  : "Upload and score CSV"}
            </span>
          </button>

          {selectedFile && !isUploading && (
            <button
              type="button"
              onClick={clearSelectedFile}
              className="workspace-button inline-flex min-h-11 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 text-sm font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]"
            >
              Clear selection
            </button>
          )}
        </div>
      </form>

      {previewError && (
        <div
          role="alert"
          className="mt-4 rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
        >
          {previewError}
        </div>
      )}

      {previewData && (
        <section
          aria-label="CSV import preview"
          className="mt-5 space-y-4 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-canvas)] p-4"
        >
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[var(--ink-primary)]">
                Import Preview (no batch created yet)
              </h3>
              <p className="mt-0.5 text-xs tabular-nums text-[var(--ink-muted)]">
                {previewData.filename} · {formatInteger(previewData.row_count)}{" "}
                rows · SHA-256{" "}
                <span className="font-mono">
                  {previewData.file_sha256.slice(0, 16)}
                </span>
              </p>
            </div>
            <span
              className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                previewData.is_valid
                  ? "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]"
                  : "border-[var(--control-border)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]"
              }`}
            >
              {previewData.is_valid
                ? "Valid — ready to submit"
                : `${formatInteger(previewData.total_errors)} validation ${
                    previewData.total_errors === 1 ? "error" : "errors"
                  }`}
            </span>
          </div>

          {previewData.is_exact_duplicate && (
            <div
              role="alert"
              aria-label="Duplicate file warning"
              className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-4 py-3 text-xs text-[var(--ink-secondary)]"
            >
              <p className="font-semibold">
                Exact repeat upload detected (matching file SHA-256 checksum)
              </p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {previewData.duplicate_batches.map((match) => (
                  <li key={match.batch_id}>
                    {match.filename} · {match.status} ·{" "}
                    {formatDateTime(match.created_at)}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {previewData.source_columns.length > 0 && (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                  Column Mapping to Strict Telco Schema
                </h4>
                {mappingDirty && (
                  <button
                    type="button"
                    onClick={() => handleRunPreview(columnMapping)}
                    disabled={previewMutation.isPending}
                    className="inline-flex min-h-9 items-center rounded-[6px] bg-[var(--accent-primary)] px-3 text-xs font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
                  >
                    Apply mapping &amp; re-validate
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  ...previewData.required_columns,
                  ...previewData.optional_columns,
                ].map((targetCol) => {
                  const isOptional =
                    previewData.optional_columns.includes(targetCol);
                  const currentSource = columnMapping[targetCol] ?? "";
                  return (
                    <label
                      key={targetCol}
                      className="flex flex-col gap-1 rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2 text-xs"
                    >
                      <span className="font-mono font-semibold text-[var(--ink-primary)]">
                        {targetCol}
                        {isOptional ? (
                          <span className="ml-1 font-sans font-normal text-[var(--ink-muted)]">
                            (opt)
                          </span>
                        ) : null}
                      </span>
                      <select
                        aria-label={`Map column ${targetCol}`}
                        value={currentSource}
                        onChange={(e) => {
                          const nextVal = e.target.value;
                          setColumnMapping((prev) => {
                            const updated = { ...prev };
                            if (!nextVal) {
                              delete updated[targetCol];
                            } else {
                              updated[targetCol] = nextVal;
                            }
                            return updated;
                          });
                          setMappingDirty(true);
                        }}
                        className="h-9 rounded border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--ink-primary)]"
                      >
                        <option value="">
                          {isOptional ? "Not mapped (optional)" : "Unmapped"}
                        </option>
                        {previewData.source_columns.map((src) => (
                          <option key={src} value={src}>
                            {src}
                          </option>
                        ))}
                      </select>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {previewData.errors.length > 0 && (
            <div className="space-y-1.5">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-[var(--ink-primary)]">
                Invalid Rows &amp; Schema Errors ({previewData.errors.length}{" "}
                shown of {formatInteger(previewData.total_errors)})
              </h4>
              <div
                className="data-table-scroll max-h-56 overflow-y-auto rounded-[6px] border border-[var(--control-border)] bg-[var(--bg-surface)]"
                role="region"
                aria-label="Preview validation errors"
                tabIndex={0}
              >
                <table className="w-full min-w-[540px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] font-semibold text-[var(--ink-primary)]">
                      <th scope="col" className="w-16 px-3 py-2 text-right">
                        Row
                      </th>
                      <th scope="col" className="w-40 px-3 py-2">
                        Column
                      </th>
                      <th scope="col" className="px-3 py-2">
                        Message
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {previewData.errors.map((err, idx) => (
                      <tr key={`${err.row ?? "f"}-${err.column}-${idx}`}>
                        <td className="px-3 py-1.5 text-right font-mono tabular-nums text-[var(--ink-muted)]">
                          {err.row ?? "—"}
                        </td>
                        <td className="px-3 py-1.5 font-mono text-[var(--ink-primary)]">
                          {err.column}
                        </td>
                        <td className="px-3 py-1.5 text-[var(--ink-secondary)]">
                          {err.message}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </section>
      )}

      {feedback.kind === "queued" && (() => {
        const liveBatch = liveBatches?.find(
          (item) => item.id === feedback.response.batch_id
        );
        const liveStatus = liveBatch?.status ?? feedback.response.status;
        if (liveStatus === "completed") {
          return (
            <div
              role="status"
              className="mt-4 rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
            >
              <p className="font-semibold">
                Batch completed: {feedback.response.filename}
              </p>
              <p className="mt-0.5 text-xs tabular-nums">
                {formatInteger(liveBatch?.scored_count ?? feedback.response.row_count)} /{" "}
                {formatInteger(liveBatch?.row_count ?? feedback.response.row_count)} customer rows scored with model{" "}
                <span className="font-mono">
                  {liveBatch?.model_version ?? feedback.response.model_version ?? "current"}
                </span>
                . Open the dashboard from the table below.
              </p>
            </div>
          );
        }
        return (
          <div
            role="status"
            className="mt-4 rounded-[8px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-4 py-3 text-sm text-[var(--accent-primary)]"
          >
            <p className="font-semibold">
              Batch queued: {feedback.response.filename}
            </p>
            <p className="mt-0.5 text-xs tabular-nums">
              {formatInteger(feedback.response.row_count)} validated customer rows pinned to model{" "}
              <span className="font-mono">{feedback.response.model_version ?? "current"}</span>.
              Status polls automatically every 2.5 seconds until scoring finishes.
            </p>
          </div>
        );
      })()}

      {feedback.kind === "delayed" && (
        <div
          role="status"
          className="mt-4 rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-secondary)]"
        >
          <p className="font-semibold">
            Batch queued with processing delay: {feedback.response.filename}
          </p>
          <p className="mt-0.5 text-xs">
            {feedback.response.notice ?? BATCH_UI_LABELS.brokerDelayFallback}
          </p>
        </div>
      )}

      {feedback.kind === "validation_failed" && (
        <div
          role="alert"
          className="mt-4 rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
        >
          <p className="font-semibold">
            Validation failed for {feedback.filename} ({formatInteger(feedback.errorCount)}{" "}
            {feedback.errorCount === 1 ? "error" : "errors"})
          </p>
          <p className="mt-0.5 text-xs">
            {BATCH_UI_LABELS.noCustomersPersisted} Review the row-level validation report below or download the errors CSV.
          </p>
        </div>
      )}

      {feedback.kind === "error" && (
        <div
          role="alert"
          className="mt-4 rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
        >
          <p className="font-semibold">{feedback.title}</p>
          <p className="mt-0.5 text-xs">{feedback.description}</p>
        </div>
      )}
    </section>
  );
}
