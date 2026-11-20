"use client";

import { useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { DownloadIcon, UploadIcon } from "@/components/ui/Icons";
import { formatApiErrorMessage } from "@/components/ui/States";
import {
  ApiRequestError,
  extractValidationErrorDetails,
  getBatchTemplateUrl,
} from "@/lib/api/client";
import { useUploadBatchMutation } from "@/lib/api/queries";
import type {
  BatchItemResponse,
  BatchUploadResponse,
  UserRole,
  ValidationErrorItemSchema,
} from "@/lib/api/types";
import { formatFileSize, formatInteger } from "@/lib/format";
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

  const uploadMutation = useUploadBatchMutation();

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
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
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

    uploadMutation.mutate(
      {
        file: selectedFile,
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
            className="rounded-[8px] border border-[#fca5a5] bg-[#fef2f2] px-4 py-3 text-sm text-[#991b1b]"
          >
            {clientWarning}
          </div>
        )}

        {isUploading && (
          <div className="space-y-2 rounded-[8px] border border-[#bfdbfe] bg-[#eff6ff] px-4 py-3">
            <div className="flex items-center justify-between gap-2 text-xs font-medium text-[#1e40af]">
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
              className="h-2 w-full overflow-hidden rounded-full bg-[#dbeafe]"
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
            type="submit"
            disabled={!selectedFile || Boolean(clientWarning) || isUploading}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <UploadIcon className="h-4 w-4 shrink-0" />
            <span>{isUploading ? "Uploading..." : "Upload and score CSV"}</span>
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

      {feedback.kind === "queued" && (() => {
        const liveBatch = liveBatches?.find(
          (item) => item.id === feedback.response.batch_id
        );
        const liveStatus = liveBatch?.status ?? feedback.response.status;
        if (liveStatus === "completed") {
          return (
            <div
              role="status"
              className="mt-4 rounded-[8px] border border-[#86efac] bg-[#f0fdf4] px-4 py-3 text-sm text-[#166534]"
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
            className="mt-4 rounded-[8px] border border-[#93c5fd] bg-[#eff6ff] px-4 py-3 text-sm text-[#1e40af]"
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
          className="mt-4 rounded-[8px] border border-[#fcd34d] bg-[#fffbeb] px-4 py-3 text-sm text-[#92400e]"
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
          className="mt-4 rounded-[8px] border border-[#fca5a5] bg-[#fef2f2] px-4 py-3 text-sm text-[#991b1b]"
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
          className="mt-4 rounded-[8px] border border-[#fca5a5] bg-[#fef2f2] px-4 py-3 text-sm text-[#991b1b]"
        >
          <p className="font-semibold">{feedback.title}</p>
          <p className="mt-0.5 text-xs">{feedback.description}</p>
        </div>
      )}
    </section>
  );
}
