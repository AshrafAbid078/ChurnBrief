"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { AssumptionsPanel } from "@/components/campaigns/AssumptionsPanel";
import { CampaignOutcomesPanel } from "@/components/campaigns/CampaignOutcomesPanel";
import { CampaignPreviewResults } from "@/components/campaigns/CampaignPreviewResults";
import { CampaignBuilderForm } from "@/components/forms/CampaignBuilderForm";
import { CampaignStatusBadge } from "@/components/ui/Badges";
import { DownloadIcon, RefreshIcon } from "@/components/ui/Icons";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import {
  ApiRequestError,
  getCampaignExportCsvUrl,
  getCampaignPdfReportUrl,
} from "@/lib/api/client";
import {
  useActions,
  useApproveCampaignMutation,
  useArchiveCampaignMutation,
  useBatches,
  useCampaignDetail,
  useCurrentUser,
  useDuplicateCampaignMutation,
  usePreviewCampaignMutation,
  useReturnCampaignMutation,
  useUpdateCampaignMutation,
} from "@/lib/api/queries";
import type { CampaignWriteRequest } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { CAMPAIGN_LABELS } from "@/lib/labels";

type ActionNotice =
  | { kind: "idle" }
  | { kind: "success"; title: string; description: string }
  | { kind: "conflict"; message: string }
  | { kind: "error"; title: string; description: string };

function CampaignDetailContent() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const campaignId = typeof params?.id === "string" ? params.id : null;
  const duplicatedFrom = searchParams.get("duplicatedFrom");

  const [isEditing, setIsEditing] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [showReturnForm, setShowReturnForm] = useState(false);
  const [returnCommentDraft, setReturnCommentDraft] = useState("");
  const [editError, setEditError] = useState<unknown>(null);
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const [notice, setNotice] = useState<ActionNotice>({ kind: "idle" });

  const userQuery = useCurrentUser(true);
  const detailQuery = useCampaignDetail(campaignId, userQuery.isSuccess);
  const batchesQuery = useBatches(1, 50, userQuery.isSuccess && isEditing);
  const actionsQuery = useActions(userQuery.isSuccess && isEditing);

  const updateMutation = useUpdateCampaignMutation();
  const previewMutation = usePreviewCampaignMutation();
  const approveMutation = useApproveCampaignMutation();
  const archiveMutation = useArchiveCampaignMutation();
  const duplicateMutation = useDuplicateCampaignMutation();
  const returnMutation = useReturnCampaignMutation();

  const role = userQuery.data?.role;
  const isAnalyst = role === "analyst";
  const isManager = role === "manager";
  const campaign = detailQuery.data ?? null;
  const previewQueued = Boolean(campaign?.preview_job_id);
  const previewPending = previewQueued || previewMutation.isPending;

  function handleActionError(err: unknown) {
    if (err instanceof ApiRequestError && err.status === 409) {
      setNotice({ kind: "conflict", message: err.message });
      return;
    }
    const parsed = formatApiErrorMessage(err);
    setNotice({
      kind: "error",
      title: parsed.title,
      description: parsed.description,
    });
  }

  function handleRunPreview() {
    if (!campaign || previewPending) {
      return;
    }
    setNotice({ kind: "idle" });
    previewMutation.mutate(campaign.id, {
      onSuccess: (updated) => {
        if (updated.preview_job_id || updated.preview_job_error) return;
        setNotice({
          kind: "success",
          title: `Preview frozen at revision ${updated.revision}`,
          description:
            "Assignments and totals were computed deterministically and saved for manager review.",
        });
      },
      onError: handleActionError,
    });
  }

  function handleApprove() {
    if (!campaign || approveMutation.isPending) {
      return;
    }
    setNotice({ kind: "idle" });
    approveMutation.mutate(
      {
        campaignId: campaign.id,
        body: {
          revision: campaign.revision,
          preview_input_hash: campaign.preview_input_hash,
        },
      },
      {
        onSuccess: () => {
          setNotice({ kind: "idle" });
        },
        onError: handleActionError,
      }
    );
  }

  function handleArchive() {
    if (!campaign || archiveMutation.isPending) {
      return;
    }
    setNotice({ kind: "idle" });
    archiveMutation.mutate(campaign.id, {
      onSuccess: () => {
        setConfirmArchive(false);
        setNotice({
          kind: "success",
          title: "Campaign archived",
          description:
            "This approved campaign is now archived; CSV export is closed.",
        });
      },
      onError: (err) => {
        setConfirmArchive(false);
        handleActionError(err);
      },
    });
  }

  function handleDuplicate() {
    if (!campaign || duplicateMutation.isPending) {
      return;
    }
    setNotice({ kind: "idle" });
    duplicateMutation.mutate(
      { campaignId: campaign.id },
      {
        onSuccess: (copy) => {
          router.push(
            `/campaigns/${copy.id}?duplicatedFrom=${encodeURIComponent(campaign.id)}`
          );
        },
        onError: handleActionError,
      }
    );
  }

  function handleReturnWithComment() {
    if (!campaign || returnMutation.isPending) {
      return;
    }
    const trimmed = returnCommentDraft.trim();
    if (!trimmed) {
      setNotice({
        kind: "error",
        title: "Comment required",
        description: "Enter feedback explaining what should be revised before returning.",
      });
      return;
    }
    setNotice({ kind: "idle" });
    returnMutation.mutate(
      {
        campaignId: campaign.id,
        body: { comment: trimmed, revision: campaign.revision },
      },
      {
        onSuccess: () => {
          setShowReturnForm(false);
          setReturnCommentDraft("");
          setNotice({
            kind: "success",
            title: "Campaign returned to analyst",
            description:
              "Preview snapshot cleared and audit entry recorded. A fresh preview is required before approval.",
          });
        },
        onError: handleActionError,
      }
    );
  }

  async function handleSaveEdits(
    payload: CampaignWriteRequest,
    runPreviewAfter: boolean
  ) {
    if (!campaign) {
      return;
    }
    setEditError(null);
    setNotice({ kind: "idle" });
    setIsSavingEdit(true);
    try {
      const updated = await updateMutation.mutateAsync({
        campaignId: campaign.id,
        data: payload,
      });
      setIsEditing(false);
      if (runPreviewAfter) {
        try {
          const previewed = await previewMutation.mutateAsync(updated.id);
          if (!previewed.preview_job_id && !previewed.preview_job_error) {
            setNotice({
              kind: "success",
              title: `Edits saved and previewed (revision ${previewed.revision})`,
              description:
                "Prior preview assignments were replaced with the updated scenario snapshot.",
            });
          }
        } catch (err) {
          handleActionError(err);
        }
      } else {
        setNotice({
          kind: "success",
          title: `Edits saved (revision ${updated.revision})`,
          description:
            "Campaign returned to Draft and prior preview assignments were cleared. Run preview again before approval.",
        });
      }
    } catch (err) {
      setEditError(err);
    } finally {
      setIsSavingEdit(false);
    }
  }

  const completedBatches = (batchesQuery.data?.items ?? []).filter(
    (b) => b.status === "completed"
  );
  const catalogActions = actionsQuery.data?.items ?? [];

  return (
    <AppShell
      title={campaign ? campaign.name : "Campaign Detail"}
      subtitle={
        campaign
          ? `${campaign.batch_filename} · Model ${campaign.model_version ?? "—"} · Revision ${campaign.revision}`
          : "Inspect frozen scenario assumptions, assignments, approval state, and export."
      }
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {campaign && (
            <Link
              href={
                duplicatedFrom
                  ? `/campaigns/compare?left=${encodeURIComponent(duplicatedFrom)}&right=${encodeURIComponent(campaign.id)}`
                  : `/campaigns/compare?left=${encodeURIComponent(campaign.id)}`
              }
              className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
            >
              {duplicatedFrom ? "Compare with original" : "Compare"}
            </Link>
          )}
          <Link
            href="/campaigns"
            className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
          >
            All campaigns
          </Link>
        </div>
      }
    >
      {detailQuery.isLoading ? (
        <div className="space-y-6">
          <KpiRowSkeleton />
          <PanelSkeleton />
        </div>
      ) : detailQuery.isError || !campaign ? (
        (() => {
          const parsed = formatApiErrorMessage(detailQuery.error);
          return (
            <StatePanel
              variant={parsed.isModelMismatch ? "unavailable" : "error"}
              title={parsed.title}
              description={parsed.description}
              onRetry={() => void detailQuery.refetch()}
              action={
                <Link
                  href="/campaigns"
                  className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
                >
                  Back to campaigns
                </Link>
              }
            />
          );
        })()
      ) : (
        <div className="space-y-6">
          {/* Lifecycle Action Bar */}
          <section
            aria-label="Campaign actions"
            className="flex flex-wrap items-center justify-between gap-4 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5"
          >
            <div className="space-y-1 text-xs text-[var(--ink-secondary)]">
              <div className="flex flex-wrap items-center gap-2">
                <CampaignStatusBadge status={campaign.status} />
                <span className="font-mono tabular-nums text-[var(--ink-muted)]">
                  Revision {campaign.revision}
                  {campaign.preview_revision !== null
                    ? ` (previewed rev ${campaign.preview_revision})`
                    : ""}
                </span>
              </div>
              <p className="text-[var(--ink-muted)]">
                Created {formatDateTime(campaign.created_at)}
                {campaign.created_by_email ? ` by ${campaign.created_by_email}` : ""}
                {campaign.approved_at
                  ? ` · Approved ${formatDateTime(campaign.approved_at)}${
                      campaign.approved_by_email
                        ? ` by ${campaign.approved_by_email}`
                        : ""
                    }`
                  : ""}
                {campaign.archived_at
                  ? ` · Archived ${formatDateTime(campaign.archived_at)}`
                  : ""}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {isAnalyst && (
                <button
                  type="button"
                  onClick={handleDuplicate}
                  disabled={duplicateMutation.isPending}
                  className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {duplicateMutation.isPending
                    ? "Duplicating..."
                    : "Duplicate to draft"}
                </button>
              )}

              {isAnalyst &&
                (campaign.status === "draft" ||
                  campaign.status === "previewed") && (
                  <>
                    <button
                      type="button"
                      onClick={() => {
                        setIsEditing((prev) => !prev);
                        setEditError(null);
                      }}
                      className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
                    >
                      {isEditing ? "Close editor" : "Edit campaign"}
                    </button>
                    <button
                      type="button"
                      onClick={handleRunPreview}
                      disabled={previewPending || isEditing}
                      className="inline-flex min-h-11 items-center gap-1.5 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <RefreshIcon className="h-4 w-4 shrink-0" />
                      <span>
                        {previewPending
                          ? "Running preview..."
                          : campaign.status === "previewed"
                            ? "Re-run preview"
                            : "Run preview"}
                      </span>
                    </button>
                  </>
                )}

              {isManager && campaign.status === "previewed" && (
                <>
                  <button
                    type="button"
                    onClick={() => setShowReturnForm((prev) => !prev)}
                    disabled={returnMutation.isPending || previewQueued}
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium disabled:opacity-50"
                  >
                    {showReturnForm ? "Cancel return" : "Return with comment"}
                  </button>
                  <button
                    type="button"
                    onClick={handleApprove}
                    disabled={approveMutation.isPending || previewQueued}
                    className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {approveMutation.isPending
                      ? "Approving..."
                      : "Approve campaign"}
                  </button>
                </>
              )}

              {campaign.status === "approved" && (
                <>
                  <a
                    href={getCampaignExportCsvUrl(campaign.id)}
                    download={`campaign-${campaign.id}-approved.csv`}
                    className="inline-flex min-h-11 items-center gap-1.5 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)]"
                  >
                    <DownloadIcon className="h-4 w-4 shrink-0" />
                    <span>Export approved CSV</span>
                  </a>

                  <a
                    href={getCampaignPdfReportUrl(campaign.id)}
                    download={`campaign-${campaign.id}-approved-summary.pdf`}
                    className="workspace-button inline-flex min-h-11 items-center gap-1.5 rounded-[6px] px-3.5 text-sm font-medium"
                  >
                    <DownloadIcon className="h-4 w-4 shrink-0" />
                    <span>Download 1-page PDF</span>
                  </a>

                  {!confirmArchive ? (
                    <button
                      type="button"
                      onClick={() => setConfirmArchive(true)}
                      className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
                    >
                      Archive campaign
                    </button>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-3 py-1">
                      <span className="text-xs font-medium text-[var(--ink-secondary)]">
                        Archive closes CSV export.
                      </span>
                      <button
                        type="button"
                        onClick={handleArchive}
                        disabled={archiveMutation.isPending}
                        className="inline-flex min-h-10 items-center rounded-[6px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-3 text-xs font-semibold text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-50"
                      >
                        {archiveMutation.isPending
                          ? "Archiving..."
                          : "Confirm archive"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmArchive(false)}
                        className="workspace-button inline-flex min-h-10 items-center rounded-[6px] px-2.5 text-xs"
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                </>
              )}
            </div>
          </section>

          {/* Manager return with comment form */}
          {isManager && campaign.status === "previewed" && showReturnForm && (
            <section
              aria-label="Return campaign with comment"
              className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] p-5"
            >
              <h2 className="text-sm font-semibold text-[var(--ink-secondary)]">
                Return preview to Analyst for revision
              </h2>
              <p className="mt-1 text-xs text-[var(--ink-secondary)]">
                Returning clears the frozen preview snapshot, writes an audit
                entry, and requires a fresh preview before approval.
              </p>
              <label className="mt-3 block text-xs font-semibold text-[var(--ink-secondary)]">
                <span>Manager feedback comment</span>
                <textarea
                  rows={3}
                  maxLength={2000}
                  value={returnCommentDraft}
                  onChange={(e) => setReturnCommentDraft(e.target.value)}
                  placeholder="Describe requested budget, eligibility, or assumption revisions..."
                  className="mt-1 w-full rounded-[6px] border border-[var(--border-strong)] bg-white px-3 py-2 text-sm text-[var(--ink-primary)]"
                />
              </label>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleReturnWithComment}
                  disabled={returnMutation.isPending}
                  className="inline-flex min-h-11 items-center rounded-[6px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 text-sm font-semibold text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-50"
                >
                  {returnMutation.isPending
                    ? "Returning..."
                    : "Confirm return"}
                </button>
                <button
                  type="button"
                  onClick={() => setShowReturnForm(false)}
                  className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm"
                >
                  Cancel
                </button>
              </div>
            </section>
          )}

          {/* Manager feedback banner when returned */}
          {campaign.return_comment && (
            <section
              role="status"
              aria-label="Manager return feedback"
              className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-5 py-4 text-xs text-[var(--ink-secondary)]"
            >
              <p className="font-semibold">
                Returned by {campaign.returned_by_email ?? "Manager"}
                {campaign.returned_at
                  ? ` on ${formatDateTime(campaign.returned_at)}`
                  : ""}
                {campaign.return_revision !== null &&
                campaign.return_revision !== undefined
                  ? ` (rev ${campaign.return_revision})`
                  : ""}
              </p>
              <p className="mt-1 text-sm text-[var(--ink-primary)]">
                {campaign.return_comment}
              </p>
              {campaign.status === "draft" && (
                <p className="mt-1.5">{CAMPAIGN_LABELS.managerReturnedHint}</p>
              )}
            </section>
          )}

          {/* Duplicated-copy banner */}
          {duplicatedFrom && (
            <div
              role="status"
              className="flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-4 py-3 text-xs text-[var(--accent-primary)]"
            >
              <p className="max-w-[72ch] leading-relaxed">
                Duplicated into an independent draft. Edit budget or action
                assumptions and run preview, then compare both scenarios side by
                side.
              </p>
              <Link
                href={`/campaigns/compare?left=${encodeURIComponent(duplicatedFrom)}&right=${encodeURIComponent(campaign.id)}`}
                className="inline-flex min-h-10 items-center whitespace-nowrap rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-xs font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)]"
              >
                Compare with original
              </Link>
            </div>
          )}

          {/* Role hint for analyst on previewed campaign */}
          {isAnalyst && campaign.status === "previewed" && (
            <div
              role="status"
              className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-4 py-3 text-xs text-[var(--accent-primary)]"
            >
              {CAMPAIGN_LABELS.managerApprovalHint}
            </div>
          )}

          {/* Approved/archived immutability notice */}
          {(campaign.status === "approved" ||
            campaign.status === "archived") && (
            <div
              role="status"
              className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-4 py-3 text-xs text-[var(--ink-primary)]"
            >
              <p className="font-semibold">
                {campaign.status === "approved"
                  ? "Approved Snapshot Locked"
                  : "Archived Approved Snapshot"}
              </p>
              <p className="mt-0.5">
                {CAMPAIGN_LABELS.approvedImmutableNote}
                {campaign.approved_input_hash ? (
                  <>
                    {" "}
                    Canonical input SHA-256:{" "}
                    <span className="font-mono">
                      {campaign.approved_input_hash.slice(0, 16)}
                    </span>
                    .
                  </>
                ) : null}
              </p>
            </div>
          )}

          {/* Action feedback / 409 Conflict with Preview Again prompt */}
          {previewQueued && (
            <div role="status" className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-4 py-3 text-sm text-[var(--ink-primary)]">
              Campaign preview is running in the background. Results will appear here when it finishes.
            </div>
          )}

          {campaign.preview_job_error && (
            <StatePanel
              variant="error"
              title="Campaign preview failed"
              description={campaign.preview_job_error}
            />
          )}

          {notice.kind === "success" && (
            <div
              role="status"
              className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
            >
              <p className="font-semibold">{notice.title}</p>
              <p className="mt-0.5 text-xs">{notice.description}</p>
            </div>
          )}

          {notice.kind === "conflict" && (
            <section
              role="alert"
              aria-label="Campaign conflict"
              className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] p-5 text-sm text-[var(--ink-secondary)]"
            >
              <h2 className="font-semibold">
                Preview out of date or concurrent update (409 Conflict)
              </h2>
              <p className="mt-1 text-xs leading-relaxed">
                {notice.message} {CAMPAIGN_LABELS.staleConflictPrompt}
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setNotice({ kind: "idle" });
                    void detailQuery.refetch();
                  }}
                  className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-xs font-semibold"
                >
                  Refresh campaign
                </button>
                {isAnalyst &&
                  (campaign.status === "draft" ||
                    campaign.status === "previewed") && (
                    <button
                      type="button"
                      onClick={handleRunPreview}
                      disabled={previewPending}
                      className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-xs font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
                    >
                      Preview again
                    </button>
                  )}
              </div>
            </section>
          )}

          {notice.kind === "error" && (
            <div
              role="alert"
              className="rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
            >
              <p className="font-semibold">{notice.title}</p>
              <p className="mt-0.5 text-xs">{notice.description}</p>
            </div>
          )}

          {/* Always-visible Assumptions Panel */}
          <AssumptionsPanel campaign={campaign} />

          {/* Optional inline edit builder (draft/previewed, analyst only) */}
          {isAnalyst &&
            isEditing &&
            (campaign.status === "draft" ||
              campaign.status === "previewed") && (
              <CampaignBuilderForm
                key={`edit-${campaign.id}-${campaign.revision}`}
                mode="edit"
                completedBatches={
                  completedBatches.length > 0
                    ? completedBatches
                    : [
                        {
                          id: campaign.batch_id,
                          filename: campaign.batch_filename,
                          status: "completed",
                          row_count: null,
                          scored_count: 0,
                          error_count: 0,
                          model_version_id: campaign.model_version_id,
                          model_version: campaign.model_version,
                          scoring_attempt: 1,
                          error_code: null,
                          error_message: null,
                          created_at: campaign.created_at,
                          started_at: null,
                          completed_at: null,
                        },
                      ]
                }
                catalogActions={catalogActions}
                initialCampaign={campaign}
                isSubmitting={isSavingEdit}
                submitError={editError}
                onCancel={() => {
                  setIsEditing(false);
                  setEditError(null);
                }}
                onSubmit={(payload, runPreviewAfter) => {
                  void handleSaveEdits(payload, runPreviewAfter);
                }}
              />
            )}

          {/* Preview Results or Draft Prompt */}
          {campaign.preview_totals && campaign.selection_run_id ? (
            <CampaignPreviewResults
              key={campaign.selection_run_id}
              campaignId={campaign.id}
              selectionRunId={campaign.selection_run_id}
              totals={campaign.preview_totals}
              onReloadCampaign={() => void detailQuery.refetch()}
            />
          ) : !previewQueued && (
            <StatePanel
              variant="empty"
              title="Draft has not been previewed yet"
              description={
                isAnalyst
                  ? "Run preview to evaluate all eligible customer-action pairs under the current assumptions and freeze assignments for manager approval."
                  : "This campaign is still in Draft. An Analyst must run preview before it can be reviewed and approved."
              }
              action={
                isAnalyst ? (
                  <button
                    type="button"
                    onClick={handleRunPreview}
                    disabled={previewPending}
                    className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
                  >
                    {previewPending
                      ? "Running preview..."
                      : "Run preview"}
                  </button>
                ) : undefined
              }
            />
          )}

          {(campaign.status === "approved" || campaign.status === "archived") && (
            <CampaignOutcomesPanel campaign={campaign} isAnalyst={isAnalyst} />
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function CampaignDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl p-6">
          <KpiRowSkeleton />
        </div>
      }
    >
      <CampaignDetailContent />
    </Suspense>
  );
}
