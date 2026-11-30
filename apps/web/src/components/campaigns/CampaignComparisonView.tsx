"use client";

import Link from "next/link";
import { CampaignStatusBadge, EvidenceBadge } from "@/components/ui/Badges";
import { RefreshIcon } from "@/components/ui/Icons";
import type {
  CampaignComparisonResponse,
  CampaignComparisonSideResponse,
  UserRole,
} from "@/lib/api/types";
import {
  formatCurrency,
  formatDateTime,
  formatDecimal,
  formatInteger,
  formatPercent,
  formatSignedCurrency,
  formatSignedDecimal,
  formatSignedInteger,
  getComparisonPreviewStateStyle,
} from "@/lib/format";
import { CAMPAIGN_LABELS, EVIDENCE_LABELS } from "@/lib/labels";

interface CampaignComparisonViewProps {
  comparison: CampaignComparisonResponse;
  userRole: UserRole | undefined;
  runningPreviewId: string | null;
  onRunPreview: (campaignId: string) => void;
}

function PreviewStatePill({ state }: { state: string }) {
  const { label, className } = getComparisonPreviewStateStyle(state);
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${className}`}
    >
      {label}
    </span>
  );
}

function SideSummaryCard({
  slotLabel,
  side,
  userRole,
  runningPreviewId,
  onRunPreview,
}: {
  slotLabel: string;
  side: CampaignComparisonSideResponse;
  userRole: UserRole | undefined;
  runningPreviewId: string | null;
  onRunPreview: (campaignId: string) => void;
}) {
  const isAnalyst = userRole === "analyst";
  const isManager = userRole === "manager";
  const canRunPreview =
    isAnalyst &&
    side.needs_preview &&
    (side.status === "draft" || side.status === "previewed");
  const isRunningThis =
    runningPreviewId === side.id || side.preview_state === "running";
  const managerCanApprove =
    isManager && side.status === "previewed" && side.preview_state === "ready";

  return (
    <article
      aria-label={`${slotLabel}: ${side.name}`}
      className="flex flex-col justify-between gap-4 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5"
    >
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
            {slotLabel}
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            <CampaignStatusBadge status={side.status} />
            <PreviewStatePill state={side.preview_state} />
          </div>
        </div>

        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            {side.name}
          </h2>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            {side.batch_filename} ·{" "}
            <span className="font-mono">Model {side.model_version ?? "—"}</span>{" "}
            ·{" "}
            <span className="font-mono tabular-nums">
              Rev {side.revision}
              {side.preview_revision !== null
                ? ` (previewed rev ${side.preview_revision})`
                : ""}
            </span>
          </p>
          <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
            Created {formatDateTime(side.created_at)}
            {side.created_by_email ? ` by ${side.created_by_email}` : ""}
          </p>
        </div>

        {side.preview_issue && (
          <div
            role="status"
            className="rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-3 py-2 text-xs text-[var(--ink-secondary)]"
          >
            <span className="font-semibold">{side.name}: </span>
            {side.preview_issue}
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border-subtle)] pt-3">
        <Link
          href={`/campaigns/${side.id}`}
          className={
            managerCanApprove
              ? "inline-flex min-h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)]"
              : "workspace-button inline-flex min-h-11 items-center rounded-[6px] px-3.5 text-sm font-medium"
          }
        >
          {managerCanApprove ? "Open to approve" : "Open campaign"}
        </Link>

        {canRunPreview && (
          <button
            type="button"
            onClick={() => onRunPreview(side.id)}
            disabled={isRunningThis}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshIcon className="h-4 w-4 shrink-0" />
            <span>{isRunningThis ? "Running preview..." : "Run preview"}</span>
          </button>
        )}
      </div>
    </article>
  );
}

export function CampaignComparisonView({
  comparison,
  userRole,
  runningPreviewId,
  onRunPreview,
}: CampaignComparisonViewProps) {
  const { left, right, deltas, by_action, overlap } = comparison;
  const isManager = userRole === "manager";

  const marginDiffers = Math.abs(left.margin - right.margin) > 1e-6;
  const horizonDiffers = left.horizon_months !== right.horizon_months;
  const minProbDiffers =
    Math.abs(left.min_probability - right.min_probability) > 1e-6;
  const budgetDiffers = Math.abs(left.budget - right.budget) > 1e-4;
  const noteDiffers =
    (left.assumptions_note ?? "").trim() !==
    (right.assumptions_note ?? "").trim();

  return (
    <div className="space-y-6">
      {/* Side-by-side plan header cards */}
      <section
        aria-label="Compared campaigns"
        className="grid grid-cols-1 gap-4 lg:grid-cols-2"
      >
        <SideSummaryCard
          slotLabel="Plan A (Baseline)"
          side={left}
          userRole={userRole}
          runningPreviewId={runningPreviewId}
          onRunPreview={onRunPreview}
        />
        <SideSummaryCard
          slotLabel="Plan B (Alternative)"
          side={right}
          userRole={userRole}
          runningPreviewId={runningPreviewId}
          onRunPreview={onRunPreview}
        />
      </section>

      {/* Blocking reasons when not comparable */}
      {!comparison.comparable && (
        <section
          role="alert"
          aria-label="Comparison blocked"
          className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] p-5 text-sm text-[var(--ink-secondary)]"
        >
          <h2 className="text-[17px] font-semibold tracking-[-0.015em]">
            Side-by-side scenario outcomes are unavailable
          </h2>
          <p className="mt-1 max-w-[75ch] text-xs leading-relaxed">
            Both campaigns must have a current completed preview on the same
            scored batch and pinned model version before scenario results can be
            compared.
          </p>
          <ul className="mt-3 list-disc space-y-1 pl-5 text-xs">
            {comparison.blocking_reasons.map((reason, idx) => (
              <li key={idx}>{reason}</li>
            ))}
          </ul>
        </section>
      )}

      {/* Manager guidance when comparable */}
      {comparison.comparable && isManager && (
        <div
          role="status"
          className="rounded-[8px] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-4 py-3 text-xs text-[var(--accent-primary)]"
        >
          {CAMPAIGN_LABELS.comparisonManagerApproveHint}
        </div>
      )}

      {/* Comparable scenario outcomes */}
      {comparison.comparable &&
        deltas &&
        left.preview_totals &&
        right.preview_totals && (
          <>
            <section
              aria-label="Scenario comparison metrics"
              className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]"
            >
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] px-5 py-4">
                <div>
                  <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                    Scenario Outcomes Side by Side
                  </h2>
                  <p className="mt-0.5 max-w-[74ch] text-xs text-[var(--ink-muted)]">
                    Shared batch {left.batch_filename} · Pinned model{" "}
                    <span className="font-mono">
                      {left.model_version ?? "—"}
                    </span>
                    . Difference column reports Plan B minus Plan A.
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
                aria-label="Scenario metrics comparison table"
                tabIndex={0}
              >
                <table className="w-full min-w-[720px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                      <th scope="col" className="px-4 py-3">
                        Metric
                      </th>
                      <th scope="col" className="px-4 py-3">
                        Evidence
                      </th>
                      <th scope="col" className="px-4 py-3 text-right">
                        Plan A: {left.name}
                      </th>
                      <th scope="col" className="px-4 py-3 text-right">
                        Plan B: {right.name}
                      </th>
                      <th scope="col" className="px-4 py-3 text-right">
                        Difference (B - A)
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    <tr>
                      <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                        Budget cap
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                        {EVIDENCE_LABELS.calculatedScenario}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatCurrency(left.budget)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatCurrency(right.budget)}
                      </td>
                      <td className="px-4 py-3 text-right font-medium tabular-nums text-[var(--ink-primary)]">
                        {formatSignedCurrency(deltas.budget_delta)}
                      </td>
                    </tr>

                    <tr>
                      <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                        Total spend
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                        {EVIDENCE_LABELS.calculatedScenario}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                        {formatCurrency(left.preview_totals.total_cost)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                        {formatCurrency(right.preview_totals.total_cost)}
                      </td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatSignedCurrency(deltas.total_cost_delta)}
                      </td>
                    </tr>

                    <tr>
                      <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                        Remaining budget
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                        {EVIDENCE_LABELS.calculatedScenario}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatCurrency(left.preview_totals.remaining_budget)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatCurrency(right.preview_totals.remaining_budget)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatSignedCurrency(deltas.remaining_budget_delta)}
                      </td>
                    </tr>

                    <tr>
                      <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                        Customers reached
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                        {EVIDENCE_LABELS.calculatedScenario}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                        {formatInteger(left.preview_totals.targeted_customers)}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                        {formatInteger(right.preview_totals.targeted_customers)}
                      </td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatSignedInteger(deltas.targeted_customers_delta)}
                      </td>
                    </tr>

                    <tr>
                      <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                        Expected saved customers
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                        {EVIDENCE_LABELS.calculatedScenario}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatDecimal(
                          left.preview_totals.expected_saved_customers,
                          2
                        )}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                        {formatDecimal(
                          right.preview_totals.expected_saved_customers,
                          2
                        )}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                        {formatSignedDecimal(
                          deltas.expected_saved_customers_delta,
                          2
                        )}
                      </td>
                    </tr>

                    <tr className="bg-[var(--bg-canvas)]">
                      <td className="px-4 py-3 font-semibold text-[var(--ink-primary)]">
                        Expected net gain
                      </td>
                      <td className="px-4 py-3">
                        <EvidenceBadge kind="calculatedScenario" />
                      </td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatCurrency(left.preview_totals.expected_net_gain)}
                      </td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatCurrency(right.preview_totals.expected_net_gain)}
                      </td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                        {formatSignedCurrency(deltas.expected_net_gain_delta)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            {/* Customer overlap strip */}
            {overlap && (
              <section
                aria-label="Customer overlap summary"
                className="metric-strip"
              >
                <article>
                  <span className="text-xs font-medium text-[var(--ink-muted)]">
                    Targeted in both plans
                  </span>
                  <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                    {formatInteger(overlap.shared_customers)}
                  </p>
                  <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
                    {EVIDENCE_LABELS.calculatedScenario}
                  </p>
                </article>

                <article>
                  <span className="text-xs font-medium text-[var(--ink-muted)]">
                    Same action in both plans
                  </span>
                  <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                    {formatInteger(overlap.same_action_customers)}
                  </p>
                  <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
                    Shared customers assigned the same action
                  </p>
                </article>

                <article>
                  <span className="text-xs font-medium text-[var(--ink-muted)]">
                    Reached only in Plan A
                  </span>
                  <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                    {formatInteger(overlap.left_only_customers)}
                  </p>
                  <p className="mt-1.5 truncate text-xs text-[var(--ink-muted)]">
                    {left.name}
                  </p>
                </article>

                <article>
                  <span className="text-xs font-medium text-[var(--ink-muted)]">
                    Reached only in Plan B
                  </span>
                  <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                    {formatInteger(overlap.right_only_customers)}
                  </p>
                  <p className="mt-1.5 truncate text-xs text-[var(--ink-muted)]">
                    {right.name}
                  </p>
                </article>
              </section>
            )}

            {/* Side-by-side Action Breakdown */}
            <section
              aria-label="Action comparison"
              className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]"
            >
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] px-5 py-4">
                <div>
                  <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                    Assignments &amp; Assumptions by Action
                  </h2>
                  <p className="mt-0.5 max-w-[74ch] text-xs text-[var(--ink-muted)]">
                    Action costs and save rates are{" "}
                    <span className="font-semibold">
                      {EVIDENCE_LABELS.assumed}
                    </span>
                    . Customer counts, spend, and net gain are{" "}
                    <span className="font-semibold">
                      {EVIDENCE_LABELS.calculatedScenario}
                    </span>
                    .
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <EvidenceBadge kind="assumed" />
                  <EvidenceBadge kind="calculatedScenario" />
                </div>
              </div>

              <div
                className="data-table-scroll"
                role="region"
                aria-label="Action comparison table"
                tabIndex={0}
              >
                <table className="w-full min-w-[980px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                      <th scope="col" className="px-4 py-3">
                        Action
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan A Cost ({EVIDENCE_LABELS.assumed})
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan A Save Rate ({EVIDENCE_LABELS.assumed})
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan A Assigned
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan A Net Gain ({EVIDENCE_LABELS.calculatedScenario})
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan B Cost ({EVIDENCE_LABELS.assumed})
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan B Save Rate ({EVIDENCE_LABELS.assumed})
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan B Assigned
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Plan B Net Gain ({EVIDENCE_LABELS.calculatedScenario})
                      </th>
                      <th scope="col" className="px-3 py-3 text-right">
                        Assigned Δ
                      </th>
                      <th scope="col" className="px-4 py-3 text-right">
                        Net Gain Δ
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {by_action.map((row, idx) => (
                      <tr
                        key={`${row.action_name}-${idx}`}
                        className="hover:bg-[var(--bg-hover)]"
                      >
                        <td className="px-4 py-3">
                          <div className="font-medium text-[var(--ink-primary)]">
                            {row.action_name}
                          </div>
                          {row.assumptions_differ && (
                            <span className="mt-1 inline-flex rounded-full border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-2 py-0.5 text-xs font-medium text-[var(--ink-secondary)]">
                              Assumptions differ
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                          {row.left
                            ? formatCurrency(row.left.cost_per_customer)
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                          {row.left
                            ? formatPercent(row.left.assumed_save_rate, 1)
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                          {row.left
                            ? formatInteger(row.left.targeted_customers)
                            : "0"}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                          {row.left
                            ? formatCurrency(row.left.expected_net_gain)
                            : formatCurrency(0)}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                          {row.right
                            ? formatCurrency(row.right.cost_per_customer)
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                          {row.right
                            ? formatPercent(row.right.assumed_save_rate, 1)
                            : "—"}
                        </td>
                        <td className="px-3 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                          {row.right
                            ? formatInteger(row.right.targeted_customers)
                            : "0"}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                          {row.right
                            ? formatCurrency(row.right.expected_net_gain)
                            : formatCurrency(0)}
                        </td>
                        <td className="px-3 py-3 text-right font-medium tabular-nums text-[var(--ink-primary)]">
                          {formatSignedInteger(row.targeted_customers_delta)}
                        </td>
                        <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                          {formatSignedCurrency(row.expected_net_gain_delta)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}

      {/* Always-visible Scenario Assumptions Comparison */}
      <section
        aria-label="Assumptions comparison"
        className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]"
      >
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] px-5 py-4">
          <div>
            <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
              Scenario Assumptions Comparison
            </h2>
            <p className="mt-0.5 max-w-[74ch] text-xs text-[var(--ink-muted)]">
              {CAMPAIGN_LABELS.assumptionsDisclaimer}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <EvidenceBadge kind="assumed" />
            <EvidenceBadge kind="predicted" />
          </div>
        </div>

        <div
          className="data-table-scroll"
          role="region"
          aria-label="Assumptions comparison table"
          tabIndex={0}
        >
          <table className="w-full min-w-[680px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                <th scope="col" className="px-4 py-3">
                  Assumption
                </th>
                <th scope="col" className="px-4 py-3">
                  Evidence
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Plan A: {left.name}
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  Plan B: {right.name}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              <tr className={budgetDiffers ? "bg-[var(--bg-chrome)]" : undefined}>
                <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                  Budget cap
                </td>
                <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                  {EVIDENCE_LABELS.calculatedScenario}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatCurrency(left.budget)}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatCurrency(right.budget)}
                </td>
              </tr>

              <tr className={marginDiffers ? "bg-[var(--bg-chrome)]" : undefined}>
                <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                  Gross margin
                </td>
                <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                  {EVIDENCE_LABELS.assumed}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatPercent(left.margin, 1)}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatPercent(right.margin, 1)}
                </td>
              </tr>

              <tr className={horizonDiffers ? "bg-[var(--bg-chrome)]" : undefined}>
                <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                  Planning horizon
                </td>
                <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                  {EVIDENCE_LABELS.assumed}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatInteger(left.horizon_months)} months
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatInteger(right.horizon_months)} months
                </td>
              </tr>

              <tr className={minProbDiffers ? "bg-[var(--bg-chrome)]" : undefined}>
                <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                  Min churn probability
                </td>
                <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                  {EVIDENCE_LABELS.predicted} threshold
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatPercent(left.min_probability, 1)}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                  {formatPercent(right.min_probability, 1)}
                </td>
              </tr>

              <tr className={noteDiffers ? "bg-[var(--bg-chrome)]" : undefined}>
                <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                  Analyst note
                </td>
                <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                  {EVIDENCE_LABELS.assumed}
                </td>
                <td className="px-4 py-3 text-right text-xs text-[var(--ink-secondary)]">
                  {left.assumptions_note?.trim() || "—"}
                </td>
                <td className="px-4 py-3 text-right text-xs text-[var(--ink-secondary)]">
                  {right.assumptions_note?.trim() || "—"}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
