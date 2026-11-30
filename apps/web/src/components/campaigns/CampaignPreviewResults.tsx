"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { EvidenceBadge } from "@/components/ui/Badges";
import { PanelSkeleton, StatePanel, formatApiErrorMessage } from "@/components/ui/States";
import { ApiRequestError } from "@/lib/api/client";
import { useCampaignAssignments } from "@/lib/api/queries";
import type { CampaignPreviewTotalsResponse } from "@/lib/api/types";
import {
  formatCurrency,
  formatDecimal,
  formatInteger,
  formatPercent,
  formatProbability,
} from "@/lib/format";
import { CAMPAIGN_LABELS, EVIDENCE_LABELS } from "@/lib/labels";

interface CampaignPreviewResultsProps {
  campaignId: string;
  selectionRunId: string;
  totals: CampaignPreviewTotalsResponse;
  onReloadCampaign: () => void;
}

export function CampaignPreviewResults({
  campaignId,
  selectionRunId,
  totals,
  onReloadCampaign,
}: CampaignPreviewResultsProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [actionFilter, setActionFilter] = useState("");
  const [page, setPage] = useState(1);

  const search = useDeferredValue(searchQuery.trim());
  const assignmentsQuery = useCampaignAssignments(
    { campaignId, selectionRunId, page, search, actionId: actionFilter },
    totals.targeted_customers > 0
  );
  const assignments = assignmentsQuery.data;
  const pageRows = assignments?.items ?? [];
  const totalPages = assignments ? Math.max(1, Math.ceil(assignments.total / assignments.page_size)) : 1;

  return (
    <div className="space-y-6">
      {/* KPI strip */}
      <section aria-label="Campaign preview metrics" className="metric-strip">
        <article>
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">
              Targeted customers
            </span>
          </div>
          <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
            {formatInteger(totals.targeted_customers)}
          </p>
          <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
            {EVIDENCE_LABELS.calculatedScenario}
          </p>
        </article>

        <article>
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">
              Total spend
            </span>
          </div>
          <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
            {formatCurrency(totals.total_cost)}
          </p>
          <p className="mt-1.5 text-xs tabular-nums text-[var(--ink-muted)]">
            Remaining budget: {formatCurrency(totals.remaining_budget)}
          </p>
        </article>

        <article>
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">
              Expected net gain
            </span>
          </div>
          <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
            {formatCurrency(totals.expected_net_gain)}
          </p>
          <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
            {EVIDENCE_LABELS.calculatedScenario}
          </p>
        </article>

        <article>
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ink-muted)]">
              Expected saved customers
            </span>
          </div>
          <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
            {formatDecimal(totals.expected_saved_customers, 2)}
          </p>
          <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
            Sum of P(churn) x assumed save rate
          </p>
        </article>
      </section>

      {totals.targeted_customers === 0 && (
        <section
          role="status"
          aria-label="Zero-result explanation"
          className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] p-5 text-sm text-[var(--ink-secondary)]"
        >
          <h3 className="font-semibold">No customers selected in this scenario</h3>
          <p className="mt-1 max-w-[74ch] text-xs leading-relaxed">
            {totals.zero_result_reason ??
              "No eligible customer-action pair produced a positive expected net gain within the configured budget."}
          </p>
        </section>
      )}

      {/* By-action summary table */}
      <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] px-5 py-4">
          <div>
            <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
              Allocation by Action
            </h2>
            <p className="mt-0.5 max-w-[74ch] text-xs text-[var(--ink-muted)]">
              {CAMPAIGN_LABELS.greedyHeuristicNote}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <EvidenceBadge kind="calculatedScenario" />
            <EvidenceBadge kind="assumed" />
          </div>
        </div>

        <div
          className="data-table-scroll"
          role="region"
          aria-label="Allocation by action table"
          tabIndex={0}
        >
          <table className="w-full min-w-[760px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                <th scope="col" className="px-4 py-3">
                  Action
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Cost / Customer
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Assumed Save Rate
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Capacity
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Targeted
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Total Spend
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Expected Saved
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Expected Net Gain
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {totals.by_action.map((item) => (
                <tr
                  key={item.campaign_action_id}
                  className="hover:bg-[var(--bg-hover)]"
                >
                  <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                    {item.name}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                    {formatCurrency(item.cost_per_customer)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                    {formatPercent(item.assumed_save_rate, 1)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                    {item.max_customers === null
                      ? "Unlimited"
                      : formatInteger(item.max_customers)}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                    {formatInteger(item.targeted_customers)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                    {formatCurrency(item.total_cost)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                    {formatDecimal(item.expected_saved_customers, 2)}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                    {formatCurrency(item.expected_net_gain)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Frozen Assignments Table */}
      <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-5 py-4">
          <div>
            <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
              Frozen Customer Assignments
            </h2>
            <p className="mt-0.5 text-xs tabular-nums text-[var(--ink-muted)]">
              {formatInteger(totals.targeted_customers)} selected customers
              {assignments && (search || actionFilter)
                ? ` · ${formatInteger(assignments.total)} match filters`
                : ""}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <EvidenceBadge kind="calculatedScenario" />
            <EvidenceBadge kind="predicted" />
          </div>
        </div>

        {totals.targeted_customers > 0 && (
          <div className="flex flex-wrap items-center gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-5 py-3">
            <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
              <span>Customer ID</span>
              <input
                type="search"
                maxLength={64}
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setPage(1);
                }}
                placeholder="Filter by ID..."
                className="h-10 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
              />
            </label>

            <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink-muted)]">
              <span>Action</span>
              <select
                value={actionFilter}
                onChange={(e) => {
                  setActionFilter(e.target.value);
                  setPage(1);
                }}
                className="h-10 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
              >
                <option value="">All actions</option>
                {totals.by_action.map((action) => (
                  <option key={action.campaign_action_id} value={action.campaign_action_id}>
                    {action.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}

        {assignmentsQuery.isLoading ? (
          <div className="px-5 py-4"><PanelSkeleton height="h-32" /></div>
        ) : assignmentsQuery.isError ? (
          <StatePanel
            variant="error"
            title="Assignments unavailable"
            description={formatApiErrorMessage(assignmentsQuery.error).description}
            onRetry={() => {
              if (assignmentsQuery.error instanceof ApiRequestError && assignmentsQuery.error.status === 409) {
                onReloadCampaign();
              } else {
                void assignmentsQuery.refetch();
              }
            }}
          />
        ) : pageRows.length === 0 ? (
          <p className="px-5 py-6 text-sm text-[var(--ink-muted)]">
            {totals.targeted_customers === 0
              ? "No customer assignments were frozen for this preview."
              : "No frozen assignments match the active filter."}
          </p>
        ) : (
          <>
            <div
              className="data-table-scroll"
              role="region"
              aria-label="Frozen campaign assignments table"
              tabIndex={0}
            >
              <table className="w-full min-w-[820px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                    <th scope="col" className="w-16 px-4 py-3 text-right">
                      Rank
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Customer ID
                    </th>
                    <th scope="col" className="px-4 py-3">
                      Assigned Action
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Churn Prob ({EVIDENCE_LABELS.predicted})
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Save Rate ({EVIDENCE_LABELS.assumed})
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Customer Value
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Action Cost
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Expected Gain
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {pageRows.map((row) => (
                    <tr
                      key={row.id}
                      className="transition-colors duration-150 hover:bg-[var(--bg-hover)]"
                    >
                      <td className="px-4 py-3 text-right font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                        #{formatInteger(row.rank)}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs font-semibold whitespace-nowrap">
                        <Link
                          href={`/customers/${row.customer_id}`}
                          className="text-[var(--accent-primary)] hover:underline"
                        >
                          {row.customer_external_id}
                        </Link>
                      </td>
                      <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                        {row.action_name}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                        {formatProbability(row.probability)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatPercent(row.assumed_save_rate, 1)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatCurrency(row.customer_value)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatCurrency(row.cost)}
                      </td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatCurrency(row.expected_gain)}
                      </td>
                    </tr>
                  ))}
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
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page >= totalPages}
                    className="workspace-button inline-flex min-h-11 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
