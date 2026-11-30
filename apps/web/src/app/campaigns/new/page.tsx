"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CampaignBuilderForm } from "@/components/forms/CampaignBuilderForm";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import {
  useActions,
  useBatches,
  useBatchSegments,
  useCreateCampaignMutation,
  useCurrentUser,
  usePreviewCampaignMutation,
} from "@/lib/api/queries";
import type { CampaignWriteRequest } from "@/lib/api/types";
import { CAMPAIGN_LABELS } from "@/lib/labels";

function NewCampaignContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedBatchId = searchParams.get("batch_id");
  const requestedSegmentKey = searchParams.get("segment");

  const [submitError, setSubmitError] = useState<unknown>(null);
  const [isRunningFlow, setIsRunningFlow] = useState(false);

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatches(1, 50, userQuery.isSuccess);
  const actionsQuery = useActions(userQuery.isSuccess);
  const segmentsQuery = useBatchSegments(
    requestedBatchId,
    Boolean(requestedBatchId && requestedSegmentKey && userQuery.isSuccess)
  );
  const createMutation = useCreateCampaignMutation();
  const previewMutation = usePreviewCampaignMutation();

  const isAnalyst = userQuery.data?.role === "analyst";
  const completedBatches = (batchesQuery.data?.items ?? []).filter(
    (b) => b.status === "completed"
  );
  const catalogActions = actionsQuery.data?.items ?? [];
  const matchedSegment = requestedSegmentKey
    ? (segmentsQuery.data?.segments ?? []).find(
        (seg) => seg.key === requestedSegmentKey
      ) ?? null
    : null;
  const waitingForSegment = Boolean(
    requestedBatchId && requestedSegmentKey && segmentsQuery.isLoading
  );

  async function handleSubmit(
    payload: CampaignWriteRequest,
    runPreviewAfter: boolean
  ) {
    setSubmitError(null);
    setIsRunningFlow(true);
    try {
      const created = await createMutation.mutateAsync(payload);
      if (runPreviewAfter) {
        await previewMutation.mutateAsync(created.id);
      }
      router.push(`/campaigns/${created.id}`);
    } catch (err) {
      setSubmitError(err);
      setIsRunningFlow(false);
    }
  }

  return (
    <AppShell
      title="New Retention Campaign"
      subtitle="Choose a scored batch, set a budget, and decide which customers can receive each offer."
      actions={
        <Link
          href="/campaigns"
          className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
        >
          Back to campaigns
        </Link>
      }
    >
      {userQuery.isLoading ||
      batchesQuery.isLoading ||
      actionsQuery.isLoading ||
      waitingForSegment ? (
        <PanelSkeleton />
      ) : batchesQuery.isError || actionsQuery.isError ? (
        (() => {
          const parsed = formatApiErrorMessage(
            batchesQuery.error ?? actionsQuery.error
          );
          return (
            <StatePanel
              variant="error"
              title={parsed.title}
              description={parsed.description}
              onRetry={() => {
                void batchesQuery.refetch();
                void actionsQuery.refetch();
              }}
            />
          );
        })()
      ) : !isAnalyst ? (
        <StatePanel
          variant="unavailable"
          title="Campaign Builder is Analyst Only"
          description={CAMPAIGN_LABELS.analystOnlyBuilderNote}
          action={
            <Link
              href="/campaigns"
              className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
            >
              Review campaigns
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          {matchedSegment && (
            <div
              role="status"
              className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-4 py-3 text-xs text-[var(--accent-primary)]"
            >
              Pre-filled from segment{" "}
              <span className="font-semibold">{matchedSegment.name}</span> (
              {matchedSegment.description}). Adjust budget, actions, or
              eligibility rules as needed before previewing.
            </div>
          )}

          <CampaignBuilderForm
            key={matchedSegment ? `seg-${matchedSegment.key}` : "new-campaign"}
            mode="create"
            completedBatches={completedBatches}
            catalogActions={catalogActions}
            segmentPrefill={matchedSegment?.campaign_prefill ?? null}
            isSubmitting={isRunningFlow}
            submitError={submitError}
            onSubmit={(payload, runPreviewAfter) => {
              void handleSubmit(payload, runPreviewAfter);
            }}
          />
        </div>
      )}
    </AppShell>
  );
}

export default function NewCampaignPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl p-6">
          <KpiRowSkeleton />
        </div>
      }
    >
      <NewCampaignContent />
    </Suspense>
  );
}
