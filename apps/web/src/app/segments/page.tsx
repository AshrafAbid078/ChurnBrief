"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { EvidenceBadge } from "@/components/ui/Badges";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import {
  useBatchSegments,
  useBatchSelection,
  useCurrentUser,
} from "@/lib/api/queries";
import type { CustomerSegmentItem } from "@/lib/api/types";
import {
  formatCurrency,
  formatDate,
  formatDecimal,
  formatInteger,
  formatPercent,
  formatProbability,
} from "@/lib/format";
import { EXPOSURE_LABELS, SEGMENT_LABELS } from "@/lib/labels";

function buildExplorerHref(segment: CustomerSegmentItem): string {
  const f = segment.explorer_filters;
  const params = new URLSearchParams({ batch_id: f.batch_id });
  if (f.tier) {
    params.set("tier", f.tier);
  }
  if (f.contract) {
    params.set("contract", f.contract);
  }
  if (f.min_tenure !== null && f.min_tenure !== undefined) {
    params.set("min_tenure", String(f.min_tenure));
  }
  if (f.max_tenure !== null && f.max_tenure !== undefined) {
    params.set("max_tenure", String(f.max_tenure));
  }
  return `/customers?${params.toString()}`;
}

function SegmentsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedBatchId = searchParams.get("batch_id");

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatchSelection(requestedBatchId, userQuery.isSuccess);
  const { options: batches, selected: activeBatch } = batchesQuery;

  const segmentsQuery = useBatchSegments(
    activeBatch && activeBatch.status === "completed" ? activeBatch.id : null,
    userQuery.isSuccess
  );

  const isAnalyst = userQuery.data?.role === "analyst";
  const data = segmentsQuery.data;

  return (
    <AppShell
      title={SEGMENT_LABELS.pageTitle}
      subtitle={SEGMENT_LABELS.pageSubtitle}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <EvidenceBadge kind="predicted" />
          {batches.length > 0 && activeBatch && (
            <label className="flex min-w-0 max-w-full items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
              <span>Batch</span>
              <select
                aria-label="Select batch for segments"
                value={activeBatch.id}
                onChange={(e) =>
                  router.replace(`/segments?batch_id=${encodeURIComponent(e.target.value)}`)
                }
                className="h-11 min-w-0 max-w-[16.25rem] truncate rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
              >
                {batches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.filename} ({formatDate(b.created_at)})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      }
    >
      {batchesQuery.isLoading ? (
        <div className="space-y-6">
          <KpiRowSkeleton />
          <PanelSkeleton />
        </div>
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
      ) : !activeBatch ? (
        <StatePanel
          variant="empty"
          title="No scored batches found"
          description="Upload and score a CSV batch or load the demo batch to view customer segments."
        />
      ) : activeBatch.status !== "completed" ? (
        <StatePanel
          variant="unavailable"
          title={`Selected batch "${activeBatch.filename}" is ${activeBatch.status}`}
          description="Customer segments are available only after batch scoring completes."
          onRetry={() => void batchesQuery.refetch()}
        />
      ) : segmentsQuery.isLoading ? (
        <div className="space-y-6">
          <KpiRowSkeleton />
          <PanelSkeleton />
        </div>
      ) : segmentsQuery.isError || !data ? (
        (() => {
          const parsed = formatApiErrorMessage(segmentsQuery.error);
          return (
            <StatePanel
              variant={parsed.isModelMismatch ? "unavailable" : "error"}
              title={parsed.title}
              description={parsed.description}
              onRetry={() => void segmentsQuery.refetch()}
            />
          );
        })()
      ) : (
        <div className="space-y-6">
          <section
            aria-label="Segment exposure disclaimer"
            className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-5 py-3.5"
          >
            <p className="max-w-[78ch] text-xs leading-relaxed text-[var(--ink-secondary)]">
              {SEGMENT_LABELS.exposureNote}
            </p>
            <span className="font-mono text-xs text-[var(--ink-muted)]">
              Model {data.model_version} · {formatInteger(data.total_customers)}{" "}
              customers · {formatCurrency(data.total_revenue_at_risk, true)}{" "}
              exposure
            </span>
          </section>

          <section
            aria-label="Customer segment cards"
            className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3"
          >
            {data.segments.map((segment) => (
              <article
                key={segment.key}
                aria-label={segment.name}
                className="flex flex-col justify-between gap-4 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5"
              >
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                      {segment.name}
                    </h2>
                    <span className="whitespace-nowrap rounded-full border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-2.5 py-0.5 text-xs font-semibold tabular-nums text-[var(--ink-secondary)]">
                      {formatPercent(segment.share_of_batch, 1)}
                    </span>
                  </div>
                  <p className="text-xs leading-relaxed text-[var(--ink-muted)]">
                    {segment.description}
                  </p>

                  <dl className="grid grid-cols-2 gap-3 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                    <div>
                      <dt className="text-xs font-medium text-[var(--ink-muted)]">
                        Customers
                      </dt>
                      <dd className="mt-0.5 text-lg font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatInteger(segment.customer_count)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs font-medium text-[var(--ink-muted)]">
                        {EXPOSURE_LABELS.revenueAtRiskTitle}
                      </dt>
                      <dd className="mt-0.5 text-lg font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatCurrency(segment.annualized_revenue_exposure, true)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs font-medium text-[var(--ink-muted)]">
                        Avg churn prob (Predicted)
                      </dt>
                      <dd className="mt-0.5 text-sm font-semibold tabular-nums text-[var(--ink-secondary)]">
                        {formatProbability(segment.avg_probability)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs font-medium text-[var(--ink-muted)]">
                        Avg tenure / charge
                      </dt>
                      <dd className="mt-0.5 text-sm font-medium tabular-nums text-[var(--ink-secondary)]">
                        {formatDecimal(segment.avg_tenure, 1)}m ·{" "}
                        {formatCurrency(segment.avg_monthly_charges)}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border-subtle)] pt-3">
                  <Link
                    href={buildExplorerHref(segment)}
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-xs font-semibold"
                  >
                    Open in Explorer
                  </Link>
                  {isAnalyst && (
                    <Link
                      href={`/campaigns/new?batch_id=${encodeURIComponent(data.batch_id)}&segment=${encodeURIComponent(segment.key)}`}
                      className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-xs font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)]"
                    >
                      Draft campaign
                    </Link>
                  )}
                </div>
              </article>
            ))}
          </section>
        </div>
      )}
    </AppShell>
  );
}

export default function SegmentsPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl p-6">
          <KpiRowSkeleton />
        </div>
      }
    >
      <SegmentsContent />
    </Suspense>
  );
}
