"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CampaignStatusBadge, EvidenceBadge } from "@/components/ui/Badges";
import { RefreshIcon } from "@/components/ui/Icons";
import {
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import {
  useBatches,
  useCampaigns,
  useCurrentUser,
  useDuplicateCampaignMutation,
} from "@/lib/api/queries";
import type { CampaignStatus } from "@/lib/api/types";
import { formatCurrency, formatDate, formatInteger } from "@/lib/format";
import { CAMPAIGN_LABELS, CAMPAIGN_STATUS_LABELS } from "@/lib/labels";

const PAGE_SIZE = 25;

const STATUS_OPTIONS: readonly { value: "" | CampaignStatus; label: string }[] = [
  { value: "", label: "All statuses" },
  { value: "draft", label: CAMPAIGN_STATUS_LABELS.draft },
  { value: "previewed", label: CAMPAIGN_STATUS_LABELS.previewed },
  { value: "approved", label: CAMPAIGN_STATUS_LABELS.approved },
  { value: "archived", label: CAMPAIGN_STATUS_LABELS.archived },
];

export default function CampaignsPage() {
  const router = useRouter();
  const [statusFilter, setStatusFilter] = useState<"" | CampaignStatus>("");
  const [batchFilter, setBatchFilter] = useState("");
  const [page, setPage] = useState(1);
  const [selectedForCompare, setSelectedForCompare] = useState<string[]>([]);
  const [duplicatingId, setDuplicatingId] = useState<string | null>(null);
  const [duplicateError, setDuplicateError] = useState<unknown>(null);

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatches(1, 50, userQuery.isSuccess);
  const campaignsQuery = useCampaigns(
    {
      page,
      page_size: PAGE_SIZE,
      status: statusFilter || undefined,
      batch_id: batchFilter || undefined,
    },
    userQuery.isSuccess
  );
  const duplicateMutation = useDuplicateCampaignMutation();

  const isAnalyst = userQuery.data?.role === "analyst";
  const items = campaignsQuery.data?.items ?? [];
  const total = campaignsQuery.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const completedBatches = (batchesQuery.data?.items ?? []).filter(
    (b) => b.status === "completed"
  );

  function toggleCompareSelection(campaignId: string) {
    setSelectedForCompare((prev) => {
      if (prev.includes(campaignId)) {
        return prev.filter((id) => id !== campaignId);
      }
      if (prev.length >= 2) {
        return [prev[1], campaignId];
      }
      return [...prev, campaignId];
    });
  }

  function handleDuplicateRow(campaignId: string) {
    if (duplicatingId) {
      return;
    }
    setDuplicateError(null);
    setDuplicatingId(campaignId);
    duplicateMutation.mutate(
      { campaignId },
      {
        onSuccess: (copy) => {
          setDuplicatingId(null);
          router.push(
            `/campaigns/${copy.id}?duplicatedFrom=${encodeURIComponent(campaignId)}`
          );
        },
        onError: (err) => {
          setDuplicatingId(null);
          setDuplicateError(err);
        },
      }
    );
  }

  const compareHref =
    selectedForCompare.length === 2
      ? `/campaigns/compare?left=${encodeURIComponent(selectedForCompare[0])}&right=${encodeURIComponent(selectedForCompare[1])}`
      : selectedForCompare.length === 1
        ? `/campaigns/compare?left=${encodeURIComponent(selectedForCompare[0])}`
        : "/campaigns/compare";

  return (
    <AppShell
      title="Retention Campaigns"
      subtitle="Build a retention plan, compare a preview, or review a plan for approval."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void campaignsQuery.refetch()}
            disabled={campaignsQuery.isFetching}
            className="workspace-button inline-flex min-h-11 items-center gap-1.5 rounded-[6px] px-3 text-sm font-medium disabled:opacity-60"
          >
            <RefreshIcon className="h-4 w-4 shrink-0" />
            <span>{campaignsQuery.isFetching ? "Refreshing..." : "Refresh"}</span>
          </button>
          <Link
            href={compareHref}
            className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
          >
            {selectedForCompare.length === 2
              ? "Compare selected (2)"
              : "Compare campaigns"}
          </Link>
          {isAnalyst && (
            <Link
              href="/campaigns/new"
              className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)]"
            >
              New campaign
            </Link>
          )}
        </div>
      }
    >
      <div className="space-y-6">
        {/* Honesty framing bar */}
        <section
          aria-label="Campaign evidence disclaimer"
          className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-5 py-3.5"
        >
          <p className="max-w-[78ch] text-xs leading-relaxed text-[var(--ink-secondary)]">
            {CAMPAIGN_LABELS.assumptionsDisclaimer}
          </p>
          <div className="flex flex-wrap items-center gap-1.5">
            <EvidenceBadge kind="assumed" />
            <EvidenceBadge kind="calculatedScenario" />
          </div>
        </section>

        {/* Filter bar */}
        <section
          aria-label="Campaign filters"
          className="flex flex-wrap items-center gap-3 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-5 py-3.5"
        >
          <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
            <span>Status</span>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value as "" | CampaignStatus);
                setPage(1);
              }}
              className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
            >
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt.value || "all"} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex min-w-0 max-w-full items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
            <span>Batch</span>
            <select
              aria-label="Filter by batch"
              value={batchFilter}
              onChange={(e) => {
                setBatchFilter(e.target.value);
                setPage(1);
              }}
              className="h-11 min-w-0 max-w-[16.25rem] truncate rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
            >
              <option value="">All batches</option>
              {completedBatches.map((batch) => (
                <option key={batch.id} value={batch.id}>
                  {batch.filename} ({formatDate(batch.created_at)})
                </option>
              ))}
            </select>
          </label>

          {(statusFilter || batchFilter) && (
            <button
              type="button"
              onClick={() => {
                setStatusFilter("");
                setBatchFilter("");
                setPage(1);
              }}
              className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 text-xs font-medium"
            >
              Clear filters
            </button>
          )}
        </section>

        {duplicateError !== null && (
          <div
            role="alert"
            className="rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
          >
            <p className="font-semibold">
              {formatApiErrorMessage(duplicateError).title}
            </p>
            <p className="mt-0.5 text-xs">
              {formatApiErrorMessage(duplicateError).description}
            </p>
          </div>
        )}

        {selectedForCompare.length > 0 && (
          <section
            aria-label="Comparison selection"
            className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-5 py-3 text-xs text-[var(--accent-primary)]"
          >
            <span className="font-medium">
              {selectedForCompare.length === 2
                ? "2 campaigns selected for side-by-side comparison."
                : "1 campaign selected. Choose one more campaign to compare side by side."}
            </span>
            <div className="flex flex-wrap items-center gap-2">
              {selectedForCompare.length === 2 && (
                <Link
                  href={compareHref}
                  className="inline-flex min-h-10 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-xs font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)]"
                >
                  Compare selected campaigns
                </Link>
              )}
              <button
                type="button"
                onClick={() => setSelectedForCompare([])}
                className="workspace-button inline-flex min-h-10 items-center rounded-[6px] px-3 text-xs font-medium"
              >
                Clear selection
              </button>
            </div>
          </section>
        )}

        {campaignsQuery.isLoading ? (
          <PanelSkeleton />
        ) : campaignsQuery.isError ? (
          (() => {
            const parsed = formatApiErrorMessage(campaignsQuery.error);
            return (
              <StatePanel
                variant={parsed.isModelMismatch ? "unavailable" : "error"}
                title={parsed.title}
                description={parsed.description}
                onRetry={() => void campaignsQuery.refetch()}
              />
            );
          })()
        ) : items.length === 0 ? (
          <StatePanel
            variant="empty"
            title={
              statusFilter || batchFilter
                ? "No campaigns match these filters"
                : "No retention campaigns created yet"
            }
            description={
              isAnalyst
                ? "Create a draft campaign against a completed batch, snapshot placeholder action assumptions, and run a deterministic greedy preview."
                : "Analysts build and preview retention campaigns; previewed scenarios ready for manager approval will appear here."
            }
            action={
              isAnalyst ? (
                <Link
                  href="/campaigns/new"
                  className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)]"
                >
                  New campaign
                </Link>
              ) : undefined
            }
          />
        ) : (
          <section
            aria-label="Campaigns list"
            className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-5 py-3 text-xs text-[var(--ink-secondary)]">
              <span className="font-medium tabular-nums">
                {formatInteger(total)} campaign{total === 1 ? "" : "s"}
              </span>
              <span>
                {isAnalyst
                  ? "Analyst role: build, edit, preview, archive, and export approved campaigns."
                  : "Manager role: review frozen previews, approve, archive, and export approved campaigns."}
              </span>
            </div>

            <div
              className="data-table-scroll"
              role="region"
              aria-label="Campaigns table"
              tabIndex={0}
            >
              <table className="w-full min-w-[860px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs font-semibold text-[var(--ink-muted)]">
                    <th scope="col" className="w-12 px-3 py-3 text-center">
                      Compare
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Campaign
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Status
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Budget
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Targeted
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Spend
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Expected Net Gain
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Created
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Inspect
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {items.map((campaign) => {
                    const isChecked = selectedForCompare.includes(campaign.id);
                    return (
                    <tr
                      key={campaign.id}
                      className="transition-colors duration-150 hover:bg-[var(--bg-hover)]"
                    >
                      <td className="px-3 py-3.5 text-center">
                        <input
                          type="checkbox"
                          aria-label={`Select ${campaign.name} for comparison`}
                          checked={isChecked}
                          onChange={() => toggleCompareSelection(campaign.id)}
                          className="h-4 w-4 cursor-pointer rounded border-[var(--border-strong)] accent-[var(--accent-primary)]"
                        />
                      </td>
                      <td className="px-4 py-3.5">
                        <Link
                          href={`/campaigns/${campaign.id}`}
                          className="font-semibold text-[var(--accent-primary)] hover:underline"
                        >
                          {campaign.name}
                        </Link>
                        <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-[var(--ink-muted)]">
                          <span>{campaign.batch_filename}</span>
                          <span className="font-mono">
                            Model {campaign.model_version ?? "—"}
                          </span>
                          <span className="font-mono tabular-nums">
                            Rev {campaign.revision}
                          </span>
                        </div>
                      </td>

                      <td className="px-4 py-3.5">
                        <CampaignStatusBadge status={campaign.status} />
                      </td>

                      <td className="px-4 py-3.5 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatCurrency(campaign.budget)}
                      </td>

                      <td className="px-4 py-3.5 text-right tabular-nums text-[var(--ink-secondary)]">
                        {campaign.targeted_customers !== null
                          ? formatInteger(campaign.targeted_customers)
                          : "—"}
                      </td>

                      <td className="px-4 py-3.5 text-right tabular-nums text-[var(--ink-secondary)]">
                        {campaign.total_cost !== null
                          ? formatCurrency(campaign.total_cost)
                          : "—"}
                      </td>

                      <td className="px-4 py-3.5 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                        {campaign.expected_net_gain !== null
                          ? formatCurrency(campaign.expected_net_gain)
                          : "—"}
                      </td>

                      <td className="px-4 py-3.5 whitespace-nowrap text-xs tabular-nums text-[var(--ink-muted)]">
                        {formatDate(campaign.created_at)}
                      </td>

                      <td className="px-4 py-3.5 text-right">
                        <div className="inline-flex items-center justify-end gap-2">
                          {isAnalyst && (
                            <button
                              type="button"
                              onClick={() => handleDuplicateRow(campaign.id)}
                              disabled={duplicatingId !== null}
                              className="workspace-button inline-flex min-h-11 items-center whitespace-nowrap rounded-[6px] px-3 text-xs font-medium disabled:opacity-50"
                            >
                              {duplicatingId === campaign.id
                                ? "Copying..."
                                : "Duplicate"}
                            </button>
                          )}
                          <Link
                            href={`/campaigns/${campaign.id}`}
                            className="workspace-button inline-flex min-h-11 items-center whitespace-nowrap rounded-[6px] px-3 text-xs font-semibold"
                          >
                            Open
                          </Link>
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
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 font-medium disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page >= totalPages}
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 font-medium disabled:cursor-not-allowed disabled:opacity-50"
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
