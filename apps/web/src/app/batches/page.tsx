"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { PanelSkeleton, StatePanel, formatApiErrorMessage } from "@/components/ui/States";
import { useBatches, useCurrentUser } from "@/lib/api/queries";
import { formatDateTime, formatInteger } from "@/lib/format";

export default function BatchesPage() {
  const userQuery = useCurrentUser(true);
  const batchesQuery = useBatches(1, 50, userQuery.isSuccess);

  return (
    <AppShell
      title="Uploaded Batches"
      subtitle="Scored customer CSV snapshots registered in ChurnBrief. CSV upload, validation error downloads, and worker retries activate in Milestone 2."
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
      ) : !batchesQuery.data || batchesQuery.data.items.length === 0 ? (
        <StatePanel
          variant="empty"
          title="No batches uploaded yet"
          description="Load the initial classic Telco snapshot with python scripts/run.py load-demo."
        />
      ) : (
        <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-5 py-3 text-xs text-[var(--ink-secondary)]">
            <span>
              {formatInteger(batchesQuery.data.total)} batch
              {batchesQuery.data.total === 1 ? "" : "es"} stored
            </span>
            <span>
              {userQuery.data?.role === "analyst"
                ? "Analyst role: CSV upload and retry UI arrive in P10."
                : "Manager role: read-only access to uploaded batch status."}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs font-semibold text-[var(--ink-muted)]">
                  <th className="px-4 py-3">Filename</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Rows Scored</th>
                  <th className="px-4 py-3">Pinned Model</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {batchesQuery.data.items.map((batch) => (
                  <tr key={batch.id} className="hover:bg-[var(--bg-hover)]">
                    <td className="px-4 py-3 font-medium text-[var(--ink-primary)]">
                      {batch.filename}
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex rounded-full border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-2.5 py-0.5 text-xs font-medium text-[var(--ink-secondary)]">
                        {batch.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-[var(--ink-secondary)]">
                      {formatInteger(batch.scored_count)} /{" "}
                      {formatInteger(batch.row_count)}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-[var(--ink-secondary)]">
                      {batch.model_version ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">
                      {formatDateTime(batch.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {batch.status === "completed" ? (
                        <Link
                          href={`/dashboard?batch_id=${batch.id}`}
                          className="text-xs font-semibold text-[var(--accent-primary)] hover:underline"
                        >
                          Open dashboard
                        </Link>
                      ) : (
                        <span className="text-xs text-[var(--ink-muted)]">
                          Pending completion
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </AppShell>
  );
}
