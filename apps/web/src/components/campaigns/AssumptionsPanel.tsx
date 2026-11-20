"use client";

import { EvidenceBadge } from "@/components/ui/Badges";
import type { CampaignDetailResponse } from "@/lib/api/types";
import { formatEligibilityRule } from "@/lib/campaigns/eligibility";
import { formatCurrency, formatInteger, formatPercent } from "@/lib/format";
import { CAMPAIGN_LABELS, EVIDENCE_LABELS } from "@/lib/labels";

interface AssumptionsPanelProps {
  campaign: CampaignDetailResponse;
}

export function AssumptionsPanel({ campaign }: AssumptionsPanelProps) {
  return (
    <section
      aria-label="Campaign assumptions"
      className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
            {CAMPAIGN_LABELS.assumptionsPanelTitle}
          </h2>
          <p className="mt-1 max-w-[78ch] text-xs leading-relaxed text-[var(--ink-muted)]">
            {CAMPAIGN_LABELS.assumptionsDisclaimer}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <EvidenceBadge kind="assumed" />
          <EvidenceBadge kind="predicted" />
        </div>
      </div>

      <dl className="mt-4 grid grid-cols-1 gap-3 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div>
          <dt className="text-xs font-medium text-[var(--ink-muted)]">
            Budget cap
          </dt>
          <dd className="mt-1 text-base font-semibold tabular-nums text-[var(--ink-primary)]">
            {formatCurrency(campaign.budget)}
          </dd>
          <dd className="text-[11px] text-[var(--ink-muted)]">
            {EVIDENCE_LABELS.calculatedScenario}
          </dd>
        </div>

        <div>
          <dt className="text-xs font-medium text-[var(--ink-muted)]">
            Gross margin
          </dt>
          <dd className="mt-1 text-base font-semibold tabular-nums text-[var(--ink-primary)]">
            {formatPercent(campaign.margin, 1)}
          </dd>
          <dd className="text-[11px] text-[var(--ink-muted)]">
            {EVIDENCE_LABELS.assumed}
          </dd>
        </div>

        <div>
          <dt className="text-xs font-medium text-[var(--ink-muted)]">
            Planning horizon
          </dt>
          <dd className="mt-1 text-base font-semibold tabular-nums text-[var(--ink-primary)]">
            {formatInteger(campaign.horizon_months)} months
          </dd>
          <dd className="text-[11px] text-[var(--ink-muted)]">
            {EVIDENCE_LABELS.assumed}
          </dd>
        </div>

        <div>
          <dt className="text-xs font-medium text-[var(--ink-muted)]">
            Min churn probability
          </dt>
          <dd className="mt-1 text-base font-semibold tabular-nums text-[var(--ink-primary)]">
            {formatPercent(campaign.min_probability, 1)}
          </dd>
          <dd className="text-[11px] text-[var(--ink-muted)]">
            {EVIDENCE_LABELS.predicted} threshold
          </dd>
        </div>

        <div>
          <dt className="text-xs font-medium text-[var(--ink-muted)]">
            Pinned batch &amp; model
          </dt>
          <dd className="mt-1 truncate text-sm font-semibold text-[var(--ink-primary)]">
            {campaign.batch_filename}
          </dd>
          <dd className="font-mono text-[11px] text-[var(--ink-muted)]">
            Model {campaign.model_version ?? "—"}
          </dd>
        </div>
      </dl>

      {campaign.assumptions_note && campaign.assumptions_note.trim().length > 0 && (
        <div className="mt-3 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-4 py-2.5 text-xs text-[var(--ink-secondary)]">
          <span className="font-semibold text-[var(--ink-primary)]">
            Analyst note ({EVIDENCE_LABELS.assumed}):{" "}
          </span>
          {campaign.assumptions_note}
        </div>
      )}

      <div className="mt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
            Snapshotted Action Assumptions ({campaign.actions.length})
          </h3>
          <span className="text-[11px] text-[var(--ink-muted)]">
            Campaign-owned snapshot; insulated from later catalog edits
          </span>
        </div>

        <div
          className="data-table-scroll mt-2 rounded-[8px] border border-[var(--border-subtle)]"
          role="region"
          aria-label="Campaign action assumptions table"
          tabIndex={0}
        >
          <table className="w-full min-w-[640px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                <th scope="col" className="px-3.5 py-2.5">
                  Action
                </th>
                <th scope="col" className="px-3.5 py-2.5 text-right">
                  All-in Cost ({EVIDENCE_LABELS.assumed})
                </th>
                <th scope="col" className="px-3.5 py-2.5 text-right">
                  Save Rate ({EVIDENCE_LABELS.assumed})
                </th>
                <th scope="col" className="px-3.5 py-2.5 text-right">
                  Capacity
                </th>
                <th scope="col" className="px-3.5 py-2.5">
                  Eligibility Rules
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {campaign.actions.map((action) => (
                <tr key={action.id} className="align-top">
                  <td className="px-3.5 py-2.5 font-medium text-[var(--ink-primary)]">
                    {action.name}
                  </td>
                  <td className="px-3.5 py-2.5 text-right tabular-nums text-[var(--ink-secondary)]">
                    {formatCurrency(action.cost_per_customer)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right tabular-nums text-[var(--ink-secondary)]">
                    {formatPercent(action.assumed_save_rate, 1)}
                  </td>
                  <td className="px-3.5 py-2.5 text-right tabular-nums text-[var(--ink-secondary)]">
                    {action.max_customers === null
                      ? "Unlimited"
                      : formatInteger(action.max_customers)}
                  </td>
                  <td className="px-3.5 py-2.5 text-xs text-[var(--ink-secondary)]">
                    {action.eligibility.length === 0 ? (
                      <span className="text-[var(--ink-muted)]">
                        All customers meeting min probability
                      </span>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        {action.eligibility.map((rule, idx) => (
                          <span
                            key={`${action.id}-rule-${idx}`}
                            className="inline-flex rounded bg-[var(--bg-chrome)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink-primary)] ring-1 ring-inset ring-[var(--border-subtle)]"
                          >
                            {formatEligibilityRule(rule)}
                          </span>
                        ))}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
