"use client";

import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PanelSkeleton, StatePanel } from "@/components/ui/States";
import { useCurrentUser, useFeedbackInbox } from "@/lib/api/queries";
import { formatDateTime } from "@/lib/format";

export default function FeedbackPage() {
  const [page, setPage] = useState(1);
  const { data: user } = useCurrentUser();
  const isManager = user?.role === "manager";
  const inbox = useFeedbackInbox(isManager ? user.id : undefined, page);

  return (
    <AppShell title="Feedback inbox" subtitle="Read messages visitors send from the ChurnBrief homepage.">
      {!isManager ? (
        <StatePanel variant="unavailable" title="Manager access required" description="Managers can read visitor feedback here." />
      ) : inbox.isPending ? (
        <PanelSkeleton />
      ) : inbox.isError ? (
        <StatePanel variant="error" title="Could not load feedback" description="Try loading the inbox again." onRetry={() => void inbox.refetch()} />
      ) : (
        <div className="max-w-4xl space-y-4">
          {inbox.data.items.length === 0 ? (
            <StatePanel variant="empty" title="No messages on this page" description="Messages from the homepage appear here when visitors send feedback." />
          ) : (
            <ul className="divide-y divide-[var(--border-subtle)] rounded-xl border border-[var(--border-strong)] bg-[var(--bg-surface)]" aria-label="Visitor feedback">
              {inbox.data.items.map((item) => (
                <li className="p-5" key={item.id}>
                  <time dateTime={item.created_at} className="text-xs text-[var(--ink-muted)]">{formatDateTime(item.created_at)}</time>
                  <p className="mt-2 whitespace-pre-wrap wrap-anywhere text-sm">{item.message}</p>
                </li>
              ))}
            </ul>
          )}
          {(page > 1 || inbox.data.has_more) && (
            <nav className="flex flex-wrap items-center gap-3" aria-label="Feedback pages">
              <button type="button" className="workspace-button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span className="text-sm text-[var(--ink-muted)]">Page {page}</span>
              <button type="button" className="workspace-button" disabled={!inbox.data.has_more} onClick={() => setPage(page + 1)}>Next</button>
            </nav>
          )}
        </div>
      )}
    </AppShell>
  );
}
