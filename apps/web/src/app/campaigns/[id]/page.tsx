"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { AssumptionsPanel } from "@/components/campaigns/AssumptionsPanel";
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
import { ApiRequestError, getCampaignExportCsvUrl } from "@/lib/api/client";
import {
  useActions,
  useApproveCampaignMutation,
  useArchiveCampaignMutation,
  useBatches,
  useCampaignDetail,
  useCurrentUser,
  usePreviewCampaignMutation,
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
  const campaignId = typeof params?.id === "string" ? params.id : null;

  const [isEditing, setIsEditing] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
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

  const role = userQuery.data?.role;
  const isAnalyst = role === "analyst";
  const isManager = role === "manager";
  const campaign = detailQuery.data ?? null;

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
    if (!campaign || previewMutation.isPending) {
      return;
    }
    setNotice({ kind: "idle" });
    previewMutation.mutate(campaign.id, {
      onSuccess: (updated) => {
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
      if (runPreviewAfter) {
        const previewed = await previewMutation.mutateAsync(updated.id);
        setIsEditing(false);
        setNotice({
          kind: "success",
          title: `Edits saved and previewed (revision ${previewed.revision})`,
          description:
            "Prior preview assignments were replaced with the updated scenario snapshot.",
        });
      } else {
        setIsEditing(false);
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
        <Link
          href="/campaigns"
          className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
        >
          All campaigns
        </Link>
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
                      disabled={previewMutation.isPending || isEditing}
                      className="inline-flex min-h-11 items-center gap-1.5 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <RefreshIcon className="h-4 w-4 shrink-0" />
                      <span>
                        {previewMutation.isPending
                          ? "Running preview..."
                          : campaign.status === "previewed"
                            ? "Re-run preview"
                            : "Run preview"}
                      </span>
                    </button>
                  </>
                )}

              {isManager && campaign.status === "previewed" && (
                <button
                  type="button"
                  onClick={handleApprove}
                  disabled={approveMutation.isPending}
                  className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {approveMutation.isPending
                    ? "Approving..."
                    : "Approve campaign"}
                </button>
              )}

              {campaign.status === "approved" && (
                <>
                  <a
                    href={getCampaignExportCsvUrl(campaign.id)}
                    download={`campaign-${campaign.id}-approved.csv`}
                    className="inline-flex min-h-11 items-center gap-1.5 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-primary-hover)]"
                  >
                    <DownloadIcon className="h-4 w-4 shrink-0" />
                    <span>Export approved CSV</span>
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
                    <div className="flex flex-wrap items-center gap-2 rounded-[6px] border border-[#fcd34d] bg-[#fffbeb] px-3 py-1">
                      <span className="text-xs font-medium text-[#92400e]">
                        Archive closes CSV export.
                      </span>
                      <button
                        type="button"
                        onClick={handleArchive}
                        disabled={archiveMutation.isPending}
                        className="inline-flex min-h-10 items-center rounded-[6px] border border-[#fca5a5] bg-[#fef2f2] px-3 text-xs font-semibold text-[#991b1b] hover:bg-[#fee2e2] disabled:opacity-50"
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

          {/* Role hint for analyst on previewed campaign */}
          {isAnalyst && campaign.status === "previewed" && (
            <div
              role="status"
              className="rounded-[8px] border border-[#93c5fd] bg-[#eff6ff] px-4 py-3 text-xs text-[#1e40af]"
            >
              {CAMPAIGN_LABELS.managerApprovalHint}
            </div>
          )}

          {/* Approved/archived immutability notice */}
          {(campaign.status === "approved" ||
            campaign.status === "archived") && (
            <div
              role="status"
              className="rounded-[8px] border border-[#86efac] bg-[#f0fdf4] px-4 py-3 text-xs text-[#166534]"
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
          {notice.kind === "success" && (
            <div
              role="status"
              className="rounded-[8px] border border-[#86efac] bg-[#f0fdf4] px-4 py-3 text-sm text-[#166534]"
            >
              <p className="font-semibold">{notice.title}</p>
              <p className="mt-0.5 text-xs">{notice.description}</p>
            </div>
          )}

          {notice.kind === "conflict" && (
            <section
              role="alert"
              aria-label="Campaign conflict"
              className="rounded-[10px] border border-[#fcd34d] bg-[#fffbeb] p-5 text-sm text-[#92400e]"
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
                      disabled={previewMutation.isPending}
                      className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-xs font-semibold text-white hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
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
              className="rounded-[8px] border border-[#fca5a5] bg-[#fef2f2] px-4 py-3 text-sm text-[#991b1b]"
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
          {campaign.preview_totals ? (
            <CampaignPreviewResults
              totals={campaign.preview_totals}
              assignments={campaign.assignments}
            />
          ) : (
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
                    disabled={previewMutation.isPending}
                    className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-white hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
                  >
                    {previewMutation.isPending
                      ? "Running preview..."
                      : "Run preview"}
                  </button>
                ) : undefined
              }
            />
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
