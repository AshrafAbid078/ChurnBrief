"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CampaignComparisonView } from "@/components/campaigns/CampaignComparisonView";
import { EvidenceBadge } from "@/components/ui/Badges";
import { RefreshIcon } from "@/components/ui/Icons";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import {
  useCampaignComparison,
  useCampaigns,
  useCurrentUser,
  usePreviewCampaignMutation,
} from "@/lib/api/queries";
import { CAMPAIGN_LABELS, CAMPAIGN_STATUS_LABELS } from "@/lib/labels";

function CampaignCompareContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const leftId = searchParams.get("left") ?? "";
  const rightId = searchParams.get("right") ?? "";

  const [runningPreviewId, setRunningPreviewId] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<unknown>(null);

  const userQuery = useCurrentUser(true);
  const campaignsQuery = useCampaigns(
    { page: 1, page_size: 100 },
    userQuery.isSuccess
  );
  const sameSelection = Boolean(leftId && rightId && leftId === rightId);
  const comparisonQuery = useCampaignComparison(
    leftId || null,
    rightId || null,
    userQuery.isSuccess && !sameSelection
  );
  const previewMutation = usePreviewCampaignMutation();

  const campaigns = campaignsQuery.data?.items ?? [];

  function updatePair(nextLeft: string, nextRight: string) {
    setPreviewError(null);
    const params = new URLSearchParams();
    if (nextLeft) {
      params.set("left", nextLeft);
    }
    if (nextRight) {
      params.set("right", nextRight);
    }
    const qs = params.toString();
    router.replace(qs ? `/campaigns/compare?${qs}` : "/campaigns/compare");
  }

  function handleRunPreview(campaignId: string) {
    if (runningPreviewId) {
      return;
    }
    setPreviewError(null);
    setRunningPreviewId(campaignId);
    previewMutation.mutate(campaignId, {
      onSuccess: () => {
        setRunningPreviewId(null);
        void comparisonQuery.refetch();
      },
      onError: (err) => {
        setRunningPreviewId(null);
        setPreviewError(err);
      },
    });
  }

  return (
    <AppShell
      title="Compare Campaigns"
      subtitle="See what each plan would spend, who it could reach, and the estimated gain."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {leftId && rightId && !sameSelection && (
            <button
              type="button"
              onClick={() => void comparisonQuery.refetch()}
              disabled={comparisonQuery.isFetching}
              className="workspace-button inline-flex min-h-11 items-center gap-1.5 rounded-[6px] px-3 text-sm font-medium disabled:opacity-60"
            >
              <RefreshIcon className="h-4 w-4 shrink-0" />
              <span>
                {comparisonQuery.isFetching ? "Refreshing..." : "Refresh"}
              </span>
            </button>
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
      <div className="space-y-6">
        {/* Evidence disclaimer bar */}
        <section
          aria-label="Comparison evidence disclaimer"
          className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-5 py-3.5"
        >
          <p className="max-w-[78ch] text-xs leading-relaxed text-[var(--ink-secondary)]">
            {CAMPAIGN_LABELS.comparisonDisclaimer}
          </p>
          <div className="flex flex-wrap items-center gap-1.5">
            <EvidenceBadge kind="assumed" />
            <EvidenceBadge kind="calculatedScenario" />
          </div>
        </section>

        {/* Campaign pair selector */}
        <section
          aria-label="Select campaigns to compare"
          className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5"
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_auto_1fr] md:items-end">
            <label className="flex flex-col gap-1.5 text-xs font-semibold text-[var(--ink-muted)]">
              <span>Plan A (Baseline)</span>
              <select
                aria-label="Plan A campaign"
                value={leftId}
                onChange={(e) => updatePair(e.target.value, rightId)}
                className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm font-normal text-[var(--ink-primary)]"
              >
                <option value="">Select Plan A...</option>
                {campaigns.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} · {CAMPAIGN_STATUS_LABELS[item.status]} ·{" "}
                    {item.batch_filename} ({item.model_version ?? "—"})
                  </option>
                ))}
              </select>
            </label>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => updatePair(rightId, leftId)}
                disabled={!leftId && !rightId}
                className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 text-xs font-semibold disabled:cursor-not-allowed disabled:opacity-50"
              >
                Swap
              </button>
              {(leftId || rightId) && (
                <button
                  type="button"
                  onClick={() => updatePair("", "")}
                  className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3 text-xs font-medium"
                >
                  Clear
                </button>
              )}
            </div>

            <label className="flex flex-col gap-1.5 text-xs font-semibold text-[var(--ink-muted)]">
              <span>Plan B (Alternative)</span>
              <select
                aria-label="Plan B campaign"
                value={rightId}
                onChange={(e) => updatePair(leftId, e.target.value)}
                className="h-11 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm font-normal text-[var(--ink-primary)]"
              >
                <option value="">Select Plan B...</option>
                {campaigns.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} · {CAMPAIGN_STATUS_LABELS[item.status]} ·{" "}
                    {item.batch_filename} ({item.model_version ?? "—"})
                  </option>
                ))}
              </select>
            </label>
          </div>
        </section>

        {previewError !== null && (
          <div
            role="alert"
            className="rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-4 py-3 text-sm text-[var(--ink-primary)]"
          >
            <p className="font-semibold">
              {formatApiErrorMessage(previewError).title}
            </p>
            <p className="mt-0.5 text-xs">
              {formatApiErrorMessage(previewError).description}
            </p>
          </div>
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
        ) : sameSelection ? (
          <StatePanel
            variant="empty"
            title="Select two different campaigns"
            description="Plan A and Plan B currently point to the same campaign. Choose a different campaign in one of the selectors above to compare scenarios."
          />
        ) : !leftId || !rightId ? (
          <StatePanel
            variant="empty"
            title="Choose two campaigns to compare"
            description={CAMPAIGN_LABELS.comparisonSelectPrompt}
            action={
              campaigns.length < 2 && userQuery.data?.role === "analyst" ? (
                <Link
                  href="/campaigns/new"
                  className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)]"
                >
                  New campaign
                </Link>
              ) : undefined
            }
          />
        ) : comparisonQuery.isLoading ? (
          <div className="space-y-6">
            <KpiRowSkeleton />
            <PanelSkeleton />
          </div>
        ) : comparisonQuery.isError || !comparisonQuery.data ? (
          (() => {
            const parsed = formatApiErrorMessage(comparisonQuery.error);
            return (
              <StatePanel
                variant={parsed.isModelMismatch ? "unavailable" : "error"}
                title={parsed.title}
                description={parsed.description}
                onRetry={() => void comparisonQuery.refetch()}
              />
            );
          })()
        ) : (
          <CampaignComparisonView
            comparison={comparisonQuery.data}
            userRole={userQuery.data?.role}
            runningPreviewId={runningPreviewId}
            onRunPreview={handleRunPreview}
          />
        )}
      </div>
    </AppShell>
  );
}

export default function CampaignComparePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl p-6">
          <KpiRowSkeleton />
        </div>
      }
    >
      <CampaignCompareContent />
    </Suspense>
  );
}
