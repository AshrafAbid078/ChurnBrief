"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { AppShell } from "@/components/AppShell";
import { EvidenceBadge, RiskTierBadge } from "@/components/ui/Badges";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import { useBatchSelection, useCurrentUser, useCustomers } from "@/lib/api/queries";
import type { CustomerFilterTier, CustomerSortOption } from "@/lib/api/types";
import {
  formatCurrency,
  formatDate,
  formatFeatureName,
  formatInteger,
  formatProbability,
} from "@/lib/format";
import { EXPOSURE_LABELS, SHAP_LABELS } from "@/lib/labels";

const CONTRACT_OPTIONS = [
  "Month-to-month",
  "One year",
  "Two year",
  "One year,Two year",
] as const;

const SORT_OPTIONS: { value: CustomerSortOption; label: string }[] = [
  { value: "probability_desc", label: "Predicted probability (high to low)" },
  { value: "probability_asc", label: "Predicted probability (low to high)" },
  { value: "monthly_charges_desc", label: "Monthly charges (high to low)" },
  { value: "tenure_asc", label: "Tenure (shortest first)" },
  { value: "external_id_asc", label: "Customer ID (A to Z)" },
];

function CustomersExplorerContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const requestedBatchId = searchParams.get("batch_id");
  const tier = searchParams.get("tier");
  const tierParam: CustomerFilterTier | "" =
    tier === "high" || tier === "medium" || tier === "low" ? tier : "";
  const contractParam = CONTRACT_OPTIONS.find((contract) => contract === searchParams.get("contract")) ?? "";
  const rawMinTenure = searchParams.get("min_tenure");
  const rawMaxTenure = searchParams.get("max_tenure");
  const minTenureParam =
    rawMinTenure !== null && rawMinTenure !== "" && Number.isInteger(Number(rawMinTenure))
      ? Number(rawMinTenure)
      : undefined;
  const maxTenureParam =
    rawMaxTenure !== null && rawMaxTenure !== "" && Number.isInteger(Number(rawMaxTenure))
      ? Number(rawMaxTenure)
      : undefined;
  const searchParam = searchParams.get("search") ?? "";
  const sortParam = SORT_OPTIONS.find(({ value }) => value === searchParams.get("sort"))?.value
    ?? "probability_desc";
  const requestedPage = Number(searchParams.get("page") ?? 1);
  const pageParam = Number.isSafeInteger(requestedPage) && requestedPage >= 1 ? requestedPage : 1;

  const [searchDraft, setSearchDraft] = useState(searchParam);

  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatchSelection(requestedBatchId, userQuery.isSuccess);
  const { options: batches, selected: activeBatch } = batchesQuery;

  const customersQuery = useCustomers(
    activeBatch && activeBatch.status === "completed"
      ? {
          batch_id: activeBatch.id,
          tier: tierParam || undefined,
          contract: contractParam || undefined,
          min_tenure: minTenureParam,
          max_tenure: maxTenureParam,
          search: searchParam || undefined,
          sort: sortParam,
          page: pageParam,
          page_size: 25,
        }
      : null
  );

  function updateQuery(updates: Record<string, string | null>, resetPage = true) {
    const params = new URLSearchParams(searchParams.toString());
    if (activeBatch && !params.has("batch_id")) {
      params.set("batch_id", activeBatch.id);
    }
    for (const [key, value] of Object.entries(updates)) {
      if (value === null || value === "") {
        params.delete(key);
      } else {
        params.set(key, value);
      }
    }
    if (resetPage) {
      params.set("page", "1");
    }
    router.replace(`/customers?${params.toString()}`, { scroll: false });
  }

  function handleSearchSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    updateQuery({ search: searchDraft.trim() || null });
  }

  function handleResetFilters() {
    setSearchDraft("");
    if (activeBatch) {
      router.replace(`/customers?batch_id=${activeBatch.id}`);
    } else {
      router.replace("/customers");
    }
  }

  const totalRows = customersQuery.data?.total ?? 0;
  const pageSize = customersQuery.data?.page_size ?? 25;
  const totalPages = Math.max(1, Math.ceil(totalRows / pageSize));

  return (
    <AppShell
      title="Customer Risk Explorer"
      subtitle="Search and compare customers within a scored batch."
      actions={<EvidenceBadge kind="predicted" />}
    >
      {batchesQuery.isLoading ? (
        <PanelSkeleton />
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
          description="Load the demo batch via python scripts/run.py load-demo or upload a CSV in Milestone 2 to explore customers."
        />
      ) : activeBatch.status !== "completed" ? (
        <StatePanel
          variant="unavailable"
          title={`Selected batch "${activeBatch.filename}" is ${activeBatch.status}`}
          description="Only completed batches can be explored by customer score."
          onRetry={() => void batchesQuery.refetch()}
        />
      ) : (
        <div className="space-y-5">
          {/* Filter toolbar */}
          <section
            aria-label="Customer filters"
            className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4"
          >
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-6">
              <div className="min-w-0 xl:col-span-2">
                <label
                  htmlFor="filter-batch"
                  className="block text-xs font-medium text-[var(--ink-muted)]"
                >
                  Batch
                </label>
                <select
                  id="filter-batch"
                  value={activeBatch.id}
                  onChange={(e) => updateQuery({ batch_id: e.target.value })}
                  className="mt-1 h-11 w-full truncate rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
                >
                  {batches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.filename} ({formatDate(b.created_at)})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="filter-tier"
                  className="block text-xs font-medium text-[var(--ink-muted)]"
                >
                  Risk Tier
                </label>
                <select
                  id="filter-tier"
                  value={tierParam}
                  onChange={(e) =>
                    updateQuery({ tier: e.target.value || null })
                  }
                  className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
                >
                  <option value="">All risk tiers</option>
                  <option value="high">High risk</option>
                  <option value="medium">Medium risk</option>
                  <option value="low">Low risk</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="filter-contract"
                  className="block text-xs font-medium text-[var(--ink-muted)]"
                >
                  Contract
                </label>
                <select
                  id="filter-contract"
                  value={contractParam}
                  onChange={(e) =>
                    updateQuery({ contract: e.target.value || null })
                  }
                  className="mt-1 h-11 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
                >
                  <option value="">All contracts</option>
                  {CONTRACT_OPTIONS.map((contract) => (
                    <option key={contract} value={contract}>
                      {contract === "One year,Two year"
                        ? "Annual & Two-Year"
                        : contract}
                    </option>
                  ))}
                </select>
              </div>

              <div className="min-w-0 xl:col-span-2">
                <label
                  htmlFor="filter-sort"
                  className="block text-xs font-medium text-[var(--ink-muted)]"
                >
                  Sort Order
                </label>
                <select
                  id="filter-sort"
                  value={sortParam}
                  onChange={(e) => updateQuery({ sort: e.target.value })}
                  className="mt-1 h-11 w-full truncate rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)]"
                >
                  {SORT_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <form onSubmit={handleSearchSubmit} className="min-w-0 md:col-span-2 xl:col-span-3">
                <label
                  htmlFor="filter-search"
                  className="block text-xs font-medium text-[var(--ink-muted)]"
                >
                  Customer ID Search
                </label>
                <div className="mt-1 flex gap-1.5">
                  <input
                    id="filter-search"
                    name="customer-id"
                    type="search"
                    autoComplete="off"
                    spellCheck={false}
                    value={searchDraft}
                    onChange={(e) => setSearchDraft(e.target.value)}
                    placeholder="e.g. 7590-VHVEG…"
                    className="h-11 min-w-0 flex-1 rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)]"
                  />
                  <button
                    type="submit"
                    className="workspace-button shrink-0"
                  >
                    Search
                  </button>
                </div>
              </form>
            </div>

            {(tierParam || contractParam || searchParam) && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-subtle)] pt-3 text-xs">
                <span className="text-[var(--ink-muted)]">
                  Active filters applied on batch{" "}
                  <strong className="text-[var(--ink-primary)]">
                    {activeBatch.filename}
                  </strong>
                </span>
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="font-semibold text-[var(--accent-primary)] hover:underline"
                >
                  Reset filters
                </button>
              </div>
            )}
          </section>

          {/* Table */}
          {customersQuery.isLoading ? (
            <PanelSkeleton height="h-96" />
          ) : customersQuery.isError ? (
            (() => {
              const parsed = formatApiErrorMessage(customersQuery.error);
              return (
                <StatePanel
                  variant={parsed.isModelMismatch ? "unavailable" : "error"}
                  title={parsed.title}
                  description={parsed.description}
                  onRetry={() => void customersQuery.refetch()}
                />
              );
            })()
          ) : !customersQuery.data || customersQuery.data.items.length === 0 ? (
            <StatePanel
              variant="empty"
              title="No matching customers in this batch"
              description="Try clearing the customer ID search or switching risk tier and contract filters."
              action={
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="inline-flex h-9 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-sm font-medium text-[var(--on-accent)] hover:bg-[var(--accent-primary-hover)]"
                >
                  Reset all filters
                </button>
              }
            />
          ) : (
            <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-4 py-3 text-xs text-[var(--ink-secondary)]">
                <span className="tabular-nums" role="status">
                  Showing {(pageParam - 1) * pageSize + 1}–
                  {Math.min(pageParam * pageSize, totalRows)} of{" "}
                  {formatInteger(totalRows)} matching customers
                </span>
                <span className="text-[var(--ink-muted)]">
                  {EXPOSURE_LABELS.revenueAtRiskShort}
                </span>
              </div>

              <div className="data-table-scroll" role="region" aria-label="Customer results" tabIndex={0}>
                <table className="w-full min-w-[820px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs font-semibold text-[var(--ink-muted)]">
                      <th scope="col" className="px-4 py-3">Customer ID</th>
                      <th scope="col" className="px-4 py-3 text-right">Churn probability</th>
                      <th scope="col" className="px-4 py-3">Risk tier</th>
                      <th className="px-4 py-3">Contract</th>
                      <th className="px-4 py-3 text-right">Tenure</th>
                      <th className="px-4 py-3 text-right">Monthly Charges</th>
                      <th className="px-4 py-3 text-right">
                        {EXPOSURE_LABELS.revenueAtRiskTitle}
                      </th>
                      <th className="px-4 py-3">Top Raw-Score Driver</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {customersQuery.data.items.map((item) => {
                      const topFactor = item.top_factors[0];
                      return (
                        <tr
                          key={item.id}
                          className="transition-colors duration-150 hover:bg-[var(--bg-hover)]"
                        >
                          <td className="px-4 py-3 font-mono text-xs font-semibold whitespace-nowrap">
                            <Link
                              href={`/customers/${item.id}`}
                              className="text-[var(--accent-primary)] hover:underline"
                            >
                              {item.external_id}
                            </Link>
                          </td>
                          <td className="px-4 py-3 text-right font-semibold tabular-nums text-[var(--ink-primary)]">
                            {formatProbability(item.churn_probability)}
                          </td>
                          <td className="px-4 py-3">
                            <RiskTierBadge tier={item.risk_tier} />
                          </td>
                          <td className="px-4 py-3 text-[var(--ink-secondary)]">
                            {item.contract ?? "—"}
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                            {formatInteger(item.tenure)} mo
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                            {formatCurrency(item.monthly_charges)}
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-primary)]">
                            {formatCurrency(item.revenue_at_risk)}
                          </td>
                          <td className="px-4 py-3 text-xs text-[var(--ink-secondary)]">
                            {topFactor ? (
                              <span>
                                <span className="font-medium text-[var(--ink-primary)]">
                                  {formatFeatureName(topFactor.feature)}
                                </span>{" "}
                                <span
                                  className={
                                    topFactor.shap >= 0
                                      ? "text-[var(--ink-primary)]"
                                      : "text-[var(--ink-muted)]"
                                  }
                                >
                                  (
                                  {topFactor.shap >= 0
                                    ? SHAP_LABELS.pushesUp
                                    : SHAP_LABELS.pushesDown}
                                  )
                                </span>
                              </span>
                            ) : (
                              "—"
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Pagination */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] px-4 py-3 text-xs">
                <span className="tabular-nums text-[var(--ink-muted)]">
                  Page {formatInteger(pageParam)} of {formatInteger(totalPages)}
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={pageParam <= 1}
                    onClick={() =>
                      updateQuery({ page: String(pageParam - 1) }, false)
                    }
                    className="inline-flex h-9 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={pageParam >= totalPages}
                    onClick={() =>
                      updateQuery({ page: String(pageParam + 1) }, false)
                    }
                    className="inline-flex h-9 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            </section>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function CustomersPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl p-6">
          <KpiRowSkeleton />
        </div>
      }
    >
      <CustomersExplorerContent />
    </Suspense>
  );
}
