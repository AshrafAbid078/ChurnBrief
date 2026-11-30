"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { ContractExposureChart } from "@/components/charts/ContractExposureChart";
import { ProbabilityHistogramChart } from "@/components/charts/ProbabilityHistogramChart";
import { EvidenceBadge, RiskTierBadge } from "@/components/ui/Badges";
import { WarningIcon } from "@/components/ui/Icons";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import { isBatchActive, useBatchSelection, useBatchSummary, useCurrentUser } from "@/lib/api/queries";
import {
  formatCurrency,
  formatDate,
  formatInteger,
  formatProbability,
} from "@/lib/format";
import { BATCH_UI_LABELS, EXPOSURE_LABELS } from "@/lib/labels";

function DashboardMetric({
  label,
  value,
  detail,
  warning = false,
}: {
  label: string;
  value: string;
  detail: React.ReactNode;
  warning?: boolean;
}) {
  return (
    <article className="dashboard-card">
      <div className="flex items-start justify-between gap-2">
        <h2 className="text-sm font-semibold">{label}</h2>
        {warning && <WarningIcon className="size-[18px] shrink-0 text-[var(--risk-high-ink)]" />}
      </div>
      <p className={`metric-value ${warning ? "text-[var(--risk-high-ink)]" : ""}`}>{value}</p>
      <div className="text-xs text-[var(--ink-muted)]">{detail}</div>
    </article>
  );
}

function DashboardContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedBatchId = searchParams.get("batch_id");

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatchSelection(requestedBatchId, userQuery.isSuccess);
  const { options: batches, selected: selectedBatch } = batchesQuery;

  const isCompleted = selectedBatch?.status === "completed";
  const isAnalyst = userQuery.data?.role === "analyst";
  const summaryQuery = useBatchSummary(isCompleted ? selectedBatch.id : null);

  function handleBatchChange(nextBatchId: string) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("batch_id", nextBatchId);
    router.replace(`/dashboard?${params.toString()}`);
  }

  return (
    <AppShell
      title="Retention Risk Dashboard"
      compactHeader
      actions={
        selectedBatch && batches.length > 0 ? (
          <div className="flex min-w-0 flex-col items-start gap-3 sm:flex-row sm:items-center">
            <div className="flex h-11 w-full min-w-0 items-center gap-2 rounded-lg border border-[var(--control-border)] bg-[var(--bg-surface)] px-3 sm:flex-1">
              <label htmlFor="batch-select" className="text-xs font-medium text-[var(--ink-muted)]">Batch</label>
              <select
                id="batch-select"
                value={selectedBatch.id}
                onChange={(e) => handleBatchChange(e.target.value)}
                className="h-full min-w-0 flex-1 truncate bg-transparent text-sm text-[var(--ink-primary)]"
              >
                {batches.map((b) => (
                  <option className="bg-[var(--bg-surface)]" key={b.id} value={b.id}>
                    {b.filename} ({formatDate(b.created_at)} · {b.status})
                  </option>
                ))}
              </select>
            </div>
            {isCompleted ? (
              <Link
                href={`/customers?batch_id=${selectedBatch.id}`}
                className="inline-flex h-11 shrink-0 items-center rounded-lg bg-[var(--dashboard-action)] px-3.5 text-sm font-semibold text-white hover:bg-[var(--dashboard-action-hover)]"
              >
                Explore customers
              </Link>
            ) : (
              <button
                type="button"
                disabled
                title={BATCH_UI_LABELS.dashboardDisabledHint}
                className="inline-flex h-11 cursor-not-allowed items-center rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-3 text-sm font-medium text-[var(--ink-muted)] opacity-70"
              >
                Explore customers
              </button>
            )}
          </div>
        ) : undefined
      }
    >
      {batchesQuery.isLoading ? (
        <div className="space-y-6">
          <KpiRowSkeleton compact />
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
      ) : !selectedBatch ? (
        <StatePanel
          variant="empty"
          title="No customer batches available yet"
          description={
            isAnalyst
              ? "Upload a strict Telco CSV snapshot on the Batches page to score customers, or run python scripts/run.py load-demo for the initial 7,043-customer benchmark snapshot."
              : "No scored customer batches are available yet. Ask an Analyst to upload a Telco CSV snapshot on the Batches page."
          }
          action={
            <div className="flex flex-wrap items-center gap-2">
              {isAnalyst && (
                <Link
                  href="/batches"
                  className="inline-flex h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-sm font-semibold text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)]"
                >
                  Upload CSV batch
                </Link>
              )}
              <Link
                href="/model"
                className="inline-flex h-11 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
              >
                Inspect active model
              </Link>
            </div>
          }
        />
      ) : !isCompleted ? (
        <StatePanel
          variant={selectedBatch.status === "failed" ? "error" : "unavailable"}
          title={`Batch "${selectedBatch.filename}" is ${selectedBatch.status}`}
          description={
            selectedBatch.error_message ??
            (isBatchActive(selectedBatch.status)
              ? `${BATCH_UI_LABELS.dashboardDisabledHint} Progress is polling automatically.`
              : BATCH_UI_LABELS.dashboardDisabledHint)
          }
          onRetry={() => void batchesQuery.refetch()}
          action={
            <Link
              href="/batches"
              className="inline-flex h-11 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
            >
              View batch status
            </Link>
          }
        />
      ) : summaryQuery.isLoading ? (
        <div className="space-y-4">
          <KpiRowSkeleton compact />
          <PanelSkeleton height="h-96" />
        </div>
      ) : summaryQuery.isError || !summaryQuery.data ? (
        (() => {
          const parsed = formatApiErrorMessage(summaryQuery.error);
          return (
            <StatePanel
              variant={parsed.isModelMismatch ? "unavailable" : "error"}
              title={parsed.title}
              description={parsed.description}
              onRetry={() => void summaryQuery.refetch()}
            />
          );
        })()
      ) : (
        <div className="space-y-4">
          {/* KPI strip */}
          <section
            aria-label="Batch summary metrics"
            className="dashboard-metrics"
          >
            <DashboardMetric
              label="Scored customers"
              value={formatInteger(summaryQuery.data.total_customers)}
              detail={<span className="rounded-md bg-[var(--bg-chrome)] px-2 py-0.5 font-medium">Active batch</span>}
            />
            <DashboardMetric
              label="Average churn probability"
              value={formatProbability(summaryQuery.data.avg_churn_probability)}
              detail={<EvidenceBadge kind="predicted" />}
            />
            <DashboardMetric
              label="High-risk customers"
              value={formatInteger(summaryQuery.data.high_risk_count)}
              warning={summaryQuery.data.high_risk_count > 0}
              detail={`${formatProbability(summaryQuery.data.high_risk_count / Math.max(1, summaryQuery.data.total_customers))} of the batch`}
            />
            <DashboardMetric
              label={EXPOSURE_LABELS.revenueAtRiskTitle}
              value={formatCurrency(summaryQuery.data.total_revenue_at_risk, true)}
              detail={<EvidenceBadge kind="predicted" />}
            />
          </section>

          <ProbabilityHistogramChart
            bins={summaryQuery.data.histogram}
            highThreshold={summaryQuery.data.thresholds.high}
            mediumThreshold={summaryQuery.data.thresholds.medium}
          />

          <ContractExposureChart items={summaryQuery.data.revenue_at_risk_by_contract} />

          {/* Tier breakdown bar */}
          <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                  Customers by risk tier
                </h2>
                <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                  Open a tier to see the customers in it.
                </p>
              </div>
              <EvidenceBadge kind="predicted" />
            </div>

            {(() => {
              const total = Math.max(1, summaryQuery.data.total_customers);
              const highPct = (summaryQuery.data.tier_counts.high / total) * 100;
              const medPct = (summaryQuery.data.tier_counts.medium / total) * 100;
              const lowPct = (summaryQuery.data.tier_counts.low / total) * 100;
              return (
                <>
                  <div
                    className="mt-4 flex h-4 w-full overflow-hidden rounded-full border border-[var(--border-subtle)] bg-[var(--bg-chrome)]"
                    role="img"
                    aria-label={`High risk ${highPct.toFixed(1)}%, Medium risk ${medPct.toFixed(1)}%, Low risk ${lowPct.toFixed(1)}%`}
                  >
                    <div
                      style={{ width: `${highPct}%` }}
                      className="bg-[var(--risk-high)]"
                    />
                    <div
                      style={{ width: `${medPct}%` }}
                      className="bg-[var(--risk-medium)]"
                    />
                    <div
                      style={{ width: `${lowPct}%` }}
                      className="bg-[var(--risk-low)]"
                    />
                  </div>

                  <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                    {(
                      [
                        {
                          tier: "high" as const,
                          count: summaryQuery.data.tier_counts.high,
                          pct: highPct,
                          rule: `${formatProbability(summaryQuery.data.thresholds.high)} or higher`,
                        },
                        {
                          tier: "medium" as const,
                          count: summaryQuery.data.tier_counts.medium,
                          pct: medPct,
                          rule: `${formatProbability(summaryQuery.data.thresholds.medium)} to under ${formatProbability(summaryQuery.data.thresholds.high)}`,
                        },
                        {
                          tier: "low" as const,
                          count: summaryQuery.data.tier_counts.low,
                          pct: lowPct,
                          rule: `Under ${formatProbability(summaryQuery.data.thresholds.medium)}`,
                        },
                      ] as const
                    ).map((entry) => (
                      <Link
                        key={entry.tier}
                        href={`/customers?batch_id=${summaryQuery.data.batch_id}&tier=${entry.tier}`}
                        className="flex items-center justify-between gap-2 rounded-[6px] px-3.5 py-2.5 ring-1 ring-inset ring-[var(--border-subtle)] transition-colors duration-150 hover:bg-[var(--accent-soft)] hover:ring-[var(--border-strong)]"
                      >
                        <div className="space-y-0.5">
                          <RiskTierBadge tier={entry.tier} />
                          <div className="text-xs text-[var(--ink-muted)]">
                            {entry.rule}
                          </div>
                        </div>
                        <div className="text-right tabular-nums">
                          <div className="text-base font-semibold text-[var(--ink-primary)]">
                            {formatInteger(entry.count)}
                          </div>
                          <div className="text-xs text-[var(--ink-muted)]">
                            {entry.pct.toFixed(1)}%
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                </>
              );
            })()}
          </section>

          {/* Highest predicted risk customers table */}
          <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-5 py-4">
              <div>
                <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                  Highest Predicted Risk Customers
                </h2>
                <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                  Up to 10 customers in the high-risk tier.
                </p>
              </div>
              <div className="flex items-center gap-3">
                <EvidenceBadge kind="predicted" />
                <Link
                  href={`/customers?batch_id=${summaryQuery.data.batch_id}&tier=high`}
                  className="text-xs font-semibold text-[var(--accent-primary)] hover:underline"
                >
                  Explore high-risk customers
                </Link>
              </div>
            </div>

            {summaryQuery.data.top_high_risk_customers.length === 0 ? (
              <p className="px-5 py-6 text-sm text-[var(--ink-muted)]">
                No customers in this batch meet the high-risk threshold.
              </p>
            ) : (
              <div className="data-table-scroll" role="region" aria-label="High-risk customer results" tabIndex={0}>
                <table className="w-full min-w-[680px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-xs font-semibold text-[var(--ink-muted)]">
                      <th scope="col" className="px-4 py-3">Customer ID</th>
                      <th scope="col" className="px-4 py-3 text-right">Churn probability</th>
                      <th scope="col" className="px-4 py-3">Risk tier</th>
                      <th className="px-4 py-3">Contract</th>
                      <th className="px-4 py-3 text-right">Tenure</th>
                      <th className="px-4 py-3 text-right">Monthly Charges</th>
                      <th className="px-4 py-3 text-right">
                        {EXPOSURE_LABELS.revenueAtRiskTitle}
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {summaryQuery.data.top_high_risk_customers.map((customer) => (
                      <tr
                        key={customer.id}
                        className="transition-colors duration-150 hover:bg-[var(--bg-hover)]"
                      >
                        <td className="px-4 py-3 font-mono text-xs font-semibold whitespace-nowrap">
                          <Link
                            href={`/customers/${customer.id}`}
                            className="text-[var(--accent-primary)] hover:underline"
                          >
                            {customer.external_id}
                          </Link>
                        </td>
                        <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                          {formatProbability(customer.churn_probability)}
                        </td>
                        <td className="px-4 py-3">
                          <RiskTierBadge tier={customer.risk_tier} />
                        </td>
                        <td className="px-4 py-3 text-[var(--ink-secondary)]">
                          {customer.contract}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                          {formatInteger(customer.tenure)} mo
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                          {formatCurrency(customer.monthly_charges)}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                          {formatCurrency(customer.revenue_at_risk)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </AppShell>
  );
}

export default function DashboardPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl p-6">
          <KpiRowSkeleton compact />
        </div>
      }
    >
      <DashboardContent />
    </Suspense>
  );
}
