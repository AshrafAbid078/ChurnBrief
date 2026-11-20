"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AppShell } from "@/components/AppShell";
import { ContractExposureChart } from "@/components/charts/ContractExposureChart";
import { ProbabilityHistogramChart } from "@/components/charts/ProbabilityHistogramChart";
import { EvidenceBadge, RiskTierBadge } from "@/components/ui/Badges";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import { isBatchActive, useBatches, useBatchSummary, useCurrentUser } from "@/lib/api/queries";
import {
  formatCurrency,
  formatDate,
  formatInteger,
  formatProbability,
} from "@/lib/format";
import { BATCH_UI_LABELS, EVIDENCE_LABELS, EXPOSURE_LABELS } from "@/lib/labels";

function DashboardContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestedBatchId = searchParams.get("batch_id");

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatches(1, 50, userQuery.isSuccess, {
    pollActive: Boolean(requestedBatchId),
  });
  const batches = batchesQuery.data?.items ?? [];

  const selectedBatch =
    batches.find((b) => b.id === requestedBatchId) ??
    batches.find((b) => b.status === "completed") ??
    batches[0] ??
    null;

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
      subtitle="Review churn risk and annualized revenue exposure for the selected batch."
      actions={
        selectedBatch && batches.length > 0 ? (
          <div className="flex w-full min-w-0 flex-wrap items-center gap-2 sm:w-auto">
            <label htmlFor="batch-select" className="text-xs font-medium text-[var(--ink-muted)]">
              Batch
            </label>
            <select
              id="batch-select"
              value={selectedBatch.id}
              onChange={(e) => handleBatchChange(e.target.value)}
              className="h-11 w-full min-w-0 max-w-full truncate rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)] sm:w-auto sm:max-w-[20rem]"
            >
              {batches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.filename} ({formatDate(b.created_at)} · {b.status})
                </option>
              ))}
            </select>
            {isCompleted ? (
              <Link
                href={`/customers?batch_id=${selectedBatch.id}`}
                className="inline-flex h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-3 text-sm font-semibold text-white hover:bg-[var(--accent-primary-hover)]"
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
                  className="inline-flex h-11 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-sm font-semibold text-white hover:bg-[var(--accent-primary-hover)]"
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
        <div className="space-y-6">
          <KpiRowSkeleton />
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <div className="xl:col-span-7">
              <PanelSkeleton />
            </div>
            <div className="xl:col-span-5">
              <PanelSkeleton />
            </div>
          </div>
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
        <div className="space-y-6">
          {/* KPI strip */}
          <section
            aria-label="Batch summary metrics"
            className="metric-strip"
          >
            <article>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  Scored customers
                </span>
                <span className="rounded bg-[var(--bg-chrome)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink-secondary)]">
                  {summaryQuery.data.model_version}
                </span>
              </div>
              <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                {formatInteger(summaryQuery.data.total_customers)}
              </p>
              <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
                In the selected batch
              </p>
            </article>

            <article>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  Average churn probability
                </span>
              </div>
              <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                {formatProbability(summaryQuery.data.avg_churn_probability)}
              </p>
              <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
                {EVIDENCE_LABELS.predicted}
              </p>
            </article>

            <article>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  High-risk customers
                </span>
              </div>
              <p className="mt-2 text-[26px] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                {formatInteger(summaryQuery.data.high_risk_count)}
              </p>
              <p className="mt-1.5 text-xs tabular-nums text-[var(--ink-muted)]">
                {summaryQuery.data.total_customers > 0
                  ? `${((summaryQuery.data.high_risk_count / summaryQuery.data.total_customers) * 100).toFixed(1)}% of batch (>= ${Math.round(summaryQuery.data.thresholds.high * 100)}% risk)`
                  : "0.0% of batch"}
              </p>
            </article>

            <article>
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  {EXPOSURE_LABELS.revenueAtRiskTitle}
                </span>
              </div>
              <p className="mt-2 text-[1.375rem] font-semibold leading-tight tracking-[-0.02em] tabular-nums text-[var(--ink-primary)] sm:text-[26px]">
                {formatCurrency(summaryQuery.data.total_revenue_at_risk, true)}
              </p>
              <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
                {EVIDENCE_LABELS.predicted}
              </p>
            </article>
          </section>

          {/* Tier breakdown bar */}
          <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                  Risk Tier Breakdown
                </h2>
                <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                  Select a tier to explore its customers.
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
                      className="bg-[#b91c1c]"
                    />
                    <div
                      style={{ width: `${medPct}%` }}
                      className="bg-[#d97706]"
                    />
                    <div
                      style={{ width: `${lowPct}%` }}
                      className="bg-[#15803d]"
                    />
                  </div>

                  <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                    {(
                      [
                        {
                          tier: "high" as const,
                          count: summaryQuery.data.tier_counts.high,
                          pct: highPct,
                          rule: `>= ${Math.round(summaryQuery.data.thresholds.high * 100)}% probability`,
                        },
                        {
                          tier: "medium" as const,
                          count: summaryQuery.data.tier_counts.medium,
                          pct: medPct,
                          rule: `${Math.round(summaryQuery.data.thresholds.medium * 100)}–${Math.round(summaryQuery.data.thresholds.high * 100)}% probability`,
                        },
                        {
                          tier: "low" as const,
                          count: summaryQuery.data.tier_counts.low,
                          pct: lowPct,
                          rule: `< ${Math.round(summaryQuery.data.thresholds.medium * 100)}% probability`,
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

          {/* Charts split */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
            <div className="min-w-0 xl:col-span-7">
              <ProbabilityHistogramChart
                bins={summaryQuery.data.histogram}
                highThreshold={summaryQuery.data.thresholds.high}
                mediumThreshold={summaryQuery.data.thresholds.medium}
              />
            </div>
            <div className="min-w-0 xl:col-span-5">
              <ContractExposureChart
                items={summaryQuery.data.revenue_at_risk_by_contract}
              />
            </div>
          </div>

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
          <KpiRowSkeleton />
        </div>
      }
    >
      <DashboardContent />
    </Suspense>
  );
}
