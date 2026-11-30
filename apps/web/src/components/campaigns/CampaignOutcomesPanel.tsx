"use client";

import { useState, type FormEvent } from "react";
import { DownloadIcon } from "@/components/ui/Icons";
import {
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import { getCampaignOutcomesExportUrl } from "@/lib/api/client";
import {
  useCampaignOutcomes,
  useInitializeOutcomesMutation,
  useUpdateOutcomeMutation,
} from "@/lib/api/queries";
import type {
  CampaignDetailResponse,
  CampaignOutcomeItemResponse,
  OutcomeCohort,
  OutcomeFilterStatus,
} from "@/lib/api/types";
import { formatDate, formatInteger, formatPercent } from "@/lib/format";
import { CAMPAIGN_LABELS } from "@/lib/labels";

interface CampaignOutcomesPanelProps {
  campaign: CampaignDetailResponse;
  isAnalyst: boolean;
}

function OutcomeRowEditor({
  campaignId,
  item,
  isAnalyst,
}: {
  campaignId: string;
  item: CampaignOutcomeItemResponse;
  isAnalyst: boolean;
}) {
  const [contacted, setContacted] = useState(item.contacted);
  const [accepted, setAccepted] = useState(item.accepted);
  const [churnState, setChurnState] = useState<"" | "retained" | "churned">(
    item.churned === null ? "" : item.churned ? "churned" : "retained"
  );
  const [notes, setNotes] = useState(item.notes ?? "");
  const [rowError, setRowError] = useState<string | null>(null);
  const updateMutation = useUpdateOutcomeMutation();

  const isHoldout = item.cohort === "holdout";
  const isDirty =
    contacted !== item.contacted ||
    accepted !== item.accepted ||
    (churnState === ""
      ? item.churned !== null
      : churnState === "churned"
        ? item.churned !== true
        : item.churned !== false) ||
    notes.trim() !== (item.notes ?? "").trim();

  function handleSave() {
    setRowError(null);
    updateMutation.mutate(
      {
        campaignId,
        outcomeId: item.id,
        body: {
          contacted: isHoldout ? false : contacted,
          accepted: isHoldout ? false : accepted,
          churned:
            churnState === "" ? null : churnState === "churned",
          notes: notes.trim() || null,
        },
      },
      {
        onError: (err) => {
          setRowError(formatApiErrorMessage(err).description);
        },
      }
    );
  }

  return (
    <tr className="align-top hover:bg-[var(--bg-hover)]">
      <td className="px-4 py-3 font-mono text-xs font-semibold text-[var(--ink-primary)]">
        {item.customer_external_id}
      </td>
      <td className="px-4 py-3 text-xs text-[var(--ink-secondary)]">
        {item.action_name}
      </td>
      <td className="px-4 py-3">
        <span
          className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-semibold ${
            isHoldout
              ? "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]"
              : "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
          }`}
        >
          {isHoldout ? "Holdout" : "Treatment"}
        </span>
      </td>
      <td className="px-4 py-3 text-xs">
        {isHoldout ? (
          <span className="text-[var(--ink-muted)]">No outreach (holdout)</span>
        ) : isAnalyst ? (
          <div className="flex flex-col gap-1.5">
            <label className="inline-flex items-center gap-2 text-xs text-[var(--ink-primary)]">
              <input
                type="checkbox"
                checked={contacted}
                onChange={(e) => {
                  const next = e.target.checked;
                  setContacted(next);
                  if (!next) {
                    setAccepted(false);
                  }
                }}
                className="h-4 w-4 accent-[var(--accent-primary)]"
              />
              <span>Contacted</span>
            </label>
            <label className="inline-flex items-center gap-2 text-xs text-[var(--ink-primary)]">
              <input
                type="checkbox"
                checked={accepted}
                disabled={!contacted}
                onChange={(e) => setAccepted(e.target.checked)}
                className="h-4 w-4 accent-[var(--accent-primary)] disabled:opacity-40"
              />
              <span>Accepted</span>
            </label>
          </div>
        ) : (
          <span className="text-[var(--ink-secondary)]">
            {item.contacted
              ? item.accepted
                ? "Contacted · Accepted"
                : "Contacted"
              : "Not contacted"}
          </span>
        )}
      </td>
      <td className="px-4 py-3 text-xs">
        {isAnalyst ? (
          <select
            aria-label={`Follow-up outcome for ${item.customer_external_id}`}
            value={churnState}
            onChange={(e) =>
              setChurnState(e.target.value as "" | "retained" | "churned")
            }
            className="h-9 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--ink-primary)]"
          >
            <option value="">Pending</option>
            <option value="retained">Retained</option>
            <option value="churned">Churned</option>
          </select>
        ) : (
          <span className="font-medium text-[var(--ink-primary)]">
            {item.churned === null
              ? "Pending"
              : item.churned
                ? "Churned"
                : "Retained"}
          </span>
        )}
        {item.followup_date && (
          <div className="mt-1 text-xs tabular-nums text-[var(--ink-muted)]">
            {formatDate(item.followup_date)}
          </div>
        )}
      </td>
      <td className="px-4 py-3 text-xs">
        {isAnalyst ? (
          <div className="space-y-1">
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional pilot note..."
              className="h-9 w-full min-w-[160px] rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 text-xs text-[var(--ink-primary)]"
            />
            {rowError && (
              <p className="text-xs text-[var(--ink-primary)]">{rowError}</p>
            )}
          </div>
        ) : (
          <span className="text-[var(--ink-secondary)]">
            {item.notes ?? "—"}
          </span>
        )}
      </td>
      {isAnalyst && (
        <td className="px-4 py-3 text-right">
          <button
            type="button"
            onClick={handleSave}
            disabled={!isDirty || updateMutation.isPending}
            className="workspace-button inline-flex min-h-9 items-center rounded-[6px] px-3 text-xs font-semibold disabled:cursor-not-allowed disabled:opacity-45"
          >
            {updateMutation.isPending ? "Saving..." : "Save"}
          </button>
        </td>
      )}
    </tr>
  );
}

export function CampaignOutcomesPanel({
  campaign,
  isAnalyst,
}: CampaignOutcomesPanelProps) {
  const [cohortFilter, setCohortFilter] = useState<"" | OutcomeCohort>("");
  const [statusFilter, setStatusFilter] = useState<"" | OutcomeFilterStatus>("");
  const [searchQuery, setSearchQuery] = useState("");
  const [page, setPage] = useState(1);

  const [holdoutPct, setHoldoutPct] = useState("10");
  const [holdoutSeed, setHoldoutSeed] = useState("42");
  const [followupDays, setFollowupDays] = useState("30");
  const [initError, setInitError] = useState<string | null>(null);

  const outcomesQuery = useCampaignOutcomes(
    {
      campaignId: campaign.id,
      cohort: cohortFilter || undefined,
      status: statusFilter || undefined,
      search: searchQuery.trim() || undefined,
      page,
      page_size: 25,
    },
    campaign.status === "approved" || campaign.status === "archived"
  );
  const initMutation = useInitializeOutcomesMutation();

  function handleInitialize(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setInitError(null);
    const pctNum = Number(holdoutPct);
    const seedNum = Number(holdoutSeed);
    const daysNum = Number(followupDays);
    if (!Number.isFinite(pctNum) || pctNum < 0 || pctNum > 50) {
      setInitError("Holdout percentage must be between 0% and 50%.");
      return;
    }
    if (!Number.isInteger(seedNum) || seedNum < 0) {
      setInitError("Random seed must be a non-negative integer.");
      return;
    }
    if (!Number.isInteger(daysNum) || daysNum < 1 || daysNum > 365) {
      setInitError("Follow-up window must be between 1 and 365 days.");
      return;
    }
    initMutation.mutate(
      {
        campaignId: campaign.id,
        body: {
          holdout_rate: Number((pctNum / 100).toFixed(3)),
          holdout_seed: seedNum,
          followup_window_days: daysNum,
        },
      },
      {
        onError: (err) => {
          setInitError(formatApiErrorMessage(err).description);
        },
      }
    );
  }

  const data = outcomesQuery.data;
  const summary = data?.summary;
  const totalPages = data
    ? Math.max(1, Math.ceil(data.total / data.page_size))
    : 1;

  return (
    <section
      aria-label="Campaign pilot outcome tracking"
      className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] px-5 py-4">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            Pilot Outcome Tracking &amp; Holdout Split
          </h2>
          <p className="mt-1 max-w-[78ch] text-xs leading-relaxed text-[var(--ink-muted)]">
            {CAMPAIGN_LABELS.pilotOutcomeDisclaimer}
          </p>
        </div>
        {summary?.initialized && (
          <a
            href={getCampaignOutcomesExportUrl(campaign.id)}
            download={`campaign-${campaign.id}-outcomes.csv`}
            className="workspace-button inline-flex min-h-11 items-center gap-1.5 rounded-[6px] px-3.5 text-xs font-semibold"
          >
            <DownloadIcon className="h-4 w-4 shrink-0" />
            <span>Export outcomes CSV</span>
          </a>
        )}
      </div>

      <div className="p-5">
        {outcomesQuery.isLoading ? (
          <PanelSkeleton height="h-32" />
        ) : outcomesQuery.isError ? (
          <StatePanel
            variant="error"
            title="Could not load pilot outcomes"
            description={formatApiErrorMessage(outcomesQuery.error).description}
            onRetry={() => void outcomesQuery.refetch()}
          />
        ) : !summary?.initialized ? (
          <div className="space-y-4">
            <p className="max-w-[74ch] text-sm text-[var(--ink-secondary)]">
              Pilot outcome tracking has not been initialized for this approved
              snapshot yet. Initializing splits the frozen customer assignments
              into randomized <strong>Treatment</strong> and{" "}
              <strong>Holdout</strong> groups before outreach while preserving
              campaign and model version (
              <span className="font-mono">{campaign.model_version ?? "—"}</span>
              ) attribution.
            </p>

            {isAnalyst && campaign.status === "approved" ? (
              <form
                onSubmit={handleInitialize}
                className="flex flex-wrap items-end gap-4 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4"
              >
                <label className="flex flex-col gap-1 text-xs font-semibold text-[var(--ink-muted)]">
                  <span>Holdout % (0–50)</span>
                  <input
                    type="number"
                    min={0}
                    max={50}
                    step={1}
                    value={holdoutPct}
                    onChange={(e) => setHoldoutPct(e.target.value)}
                    className="h-11 w-28 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
                  />
                </label>

                <label className="flex flex-col gap-1 text-xs font-semibold text-[var(--ink-muted)]">
                  <span>Random seed</span>
                  <input
                    type="number"
                    min={0}
                    step={1}
                    value={holdoutSeed}
                    onChange={(e) => setHoldoutSeed(e.target.value)}
                    className="h-11 w-28 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
                  />
                </label>

                <label className="flex flex-col gap-1 text-xs font-semibold text-[var(--ink-muted)]">
                  <span>Follow-up window (days)</span>
                  <input
                    type="number"
                    min={1}
                    max={365}
                    step={1}
                    value={followupDays}
                    onChange={(e) => setFollowupDays(e.target.value)}
                    className="h-11 w-36 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm tabular-nums text-[var(--ink-primary)]"
                  />
                </label>

                <button
                  type="submit"
                  disabled={initMutation.isPending}
                  className="inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
                >
                  {initMutation.isPending
                    ? "Initializing..."
                    : "Initialize pilot tracking"}
                </button>

                {initError && (
                  <p role="alert" className="w-full text-xs text-[var(--ink-primary)]">
                    {initError}
                  </p>
                )}
              </form>
            ) : (
              <p className="text-xs text-[var(--ink-muted)]">
                An Analyst can initialize pilot tracking and holdout assignment
                on an approved campaign.
              </p>
            )}
          </div>
        ) : (
          <div className="space-y-5">
            {/* Cohort summary metrics */}
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--accent-primary)]">
                  Treatment Cohort
                </p>
                <p className="mt-1.5 text-2xl font-semibold tabular-nums text-[var(--ink-primary)]">
                  {formatInteger(summary.treatment.assigned_count)} assigned
                </p>
                <p className="mt-1 text-xs tabular-nums text-[var(--ink-secondary)]">
                  Contacted: {formatInteger(summary.treatment.contacted_count)}{" "}
                  · Accepted: {formatInteger(summary.treatment.accepted_count)}
                </p>
                <p className="mt-1 text-xs tabular-nums text-[var(--ink-muted)]">
                  Observed churn:{" "}
                  {summary.treatment.observed_churn_rate !== null
                    ? `${formatPercent(summary.treatment.observed_churn_rate, 1)} (${summary.treatment.observed_followup_count} followed up)`
                    : "Pending follow-up"}
                </p>
              </div>

              <div className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--ink-secondary)]">
                  Holdout Cohort (No Outreach)
                </p>
                <p className="mt-1.5 text-2xl font-semibold tabular-nums text-[var(--ink-primary)]">
                  {formatInteger(summary.holdout.assigned_count)} held out
                </p>
                <p className="mt-1 text-xs tabular-nums text-[var(--ink-secondary)]">
                  Rate:{" "}
                  {summary.holdout_rate !== null
                    ? formatPercent(summary.holdout_rate, 1)
                    : "—"}{" "}
                  · Seed: {summary.holdout_seed ?? "—"} · Window:{" "}
                  {summary.followup_window_days ?? "—"}d
                </p>
                <p className="mt-1 text-xs tabular-nums text-[var(--ink-muted)]">
                  Observed churn:{" "}
                  {summary.holdout.observed_churn_rate !== null
                    ? `${formatPercent(summary.holdout.observed_churn_rate, 1)} (${summary.holdout.observed_followup_count} followed up)`
                    : "Pending follow-up"}
                </p>
              </div>

              <div className="rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                  Observed Retention Lift
                </p>
                <p className="mt-1.5 text-2xl font-semibold tabular-nums text-[var(--ink-primary)]">
                  {summary.observed_retention_lift !== null
                    ? `${summary.observed_retention_lift >= 0 ? "+" : ""}${formatPercent(summary.observed_retention_lift, 1)}`
                    : "Awaiting follow-up"}
                </p>
                <p className="mt-1 text-xs text-[var(--ink-muted)]">
                  Holdout churn rate minus treatment churn rate (Model{" "}
                  <span className="font-mono">
                    {summary.model_version ?? "—"}
                  </span>
                  ). Includes dated follow-ups within the window from pilot initialization.
                </p>
              </div>
            </div>

            {/* Filters */}
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
                <span>Cohort</span>
                <select
                  aria-label="Filter outcomes by cohort"
                  value={cohortFilter}
                  onChange={(e) => {
                    setCohortFilter(e.target.value as "" | OutcomeCohort);
                    setPage(1);
                  }}
                  className="h-10 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--ink-primary)]"
                >
                  <option value="">All cohorts</option>
                  <option value="treatment">Treatment</option>
                  <option value="holdout">Holdout</option>
                </select>
              </label>

              <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
                <span>Status</span>
                <select
                  aria-label="Filter outcomes by status"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value as "" | OutcomeFilterStatus);
                    setPage(1);
                  }}
                  className="h-10 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--ink-primary)]"
                >
                  <option value="">All statuses</option>
                  <option value="pending">Pending follow-up</option>
                  <option value="contacted">Contacted</option>
                  <option value="accepted">Accepted</option>
                  <option value="retained">Retained</option>
                  <option value="churned">Churned</option>
                </select>
              </label>

              <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
                <span>Customer ID</span>
                <input
                  type="search"
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Search ID..."
                  className="h-10 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--ink-primary)]"
                />
              </label>
            </div>

            {/* Table */}
            <div
              className="data-table-scroll rounded-[8px] border border-[var(--border-subtle)]"
              role="region"
              aria-label="Pilot outcome records table"
              tabIndex={0}
            >
              <table className="w-full min-w-[820px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                    <th scope="col" className="px-4 py-2.5">
                      Customer ID
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Assigned Offer
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Cohort
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Outreach &amp; Acceptance
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Follow-up Outcome
                    </th>
                    <th scope="col" className="px-4 py-2.5">
                      Notes
                    </th>
                    {isAnalyst && (
                      <th scope="col" className="px-4 py-2.5 text-right">
                        Update
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {(data?.items ?? []).map((item) => (
                    <OutcomeRowEditor
                      key={`${item.id}-${item.updated_at}`}
                      campaignId={campaign.id}
                      item={item}
                      isAnalyst={isAnalyst}
                    />
                  ))}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div className="flex items-center justify-between text-xs text-[var(--ink-secondary)]">
                <span className="tabular-nums">
                  Page {formatInteger(page)} of {formatInteger(totalPages)}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page <= 1}
                    className="workspace-button inline-flex min-h-10 items-center rounded-[6px] px-3 disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page >= totalPages}
                    className="workspace-button inline-flex min-h-10 items-center rounded-[6px] px-3 disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
