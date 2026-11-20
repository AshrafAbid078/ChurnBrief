"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CampaignBuilderForm } from "@/components/forms/CampaignBuilderForm";
import {
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import {
  useActions,
  useBatches,
  useCreateCampaignMutation,
  useCurrentUser,
  usePreviewCampaignMutation,
} from "@/lib/api/queries";
import type { CampaignWriteRequest } from "@/lib/api/types";
import { CAMPAIGN_LABELS } from "@/lib/labels";

export default function NewCampaignPage() {
  const router = useRouter();
  const [submitError, setSubmitError] = useState<unknown>(null);
  const [isRunningFlow, setIsRunningFlow] = useState(false);

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatches(1, 50, userQuery.isSuccess);
  const actionsQuery = useActions(userQuery.isSuccess);
  const createMutation = useCreateCampaignMutation();
  const previewMutation = usePreviewCampaignMutation();

  const isAnalyst = userQuery.data?.role === "analyst";
  const completedBatches = (batchesQuery.data?.items ?? []).filter(
    (b) => b.status === "completed"
  );
  const catalogActions = actionsQuery.data?.items ?? [];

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
      subtitle="Configure budget, assumed margin and horizon, snapshotted action assumptions, and whitelisted eligibility rules."
      actions={
        <Link
          href="/campaigns"
          className="workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
        >
          Back to campaigns
        </Link>
      }
    >
      {userQuery.isLoading || batchesQuery.isLoading || actionsQuery.isLoading ? (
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
        <CampaignBuilderForm
          mode="create"
          completedBatches={completedBatches}
          catalogActions={catalogActions}
          isSubmitting={isRunningFlow}
          submitError={submitError}
          onSubmit={(payload, runPreviewAfter) => {
            void handleSubmit(payload, runPreviewAfter);
          }}
        />
      )}
    </AppShell>
  );
}
