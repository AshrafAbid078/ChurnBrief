"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { EvidenceBadge } from "@/components/ui/Badges";
import { useCurrentUser } from "@/lib/api/queries";
import { EXPOSURE_LABELS } from "@/lib/labels";

export default function CampaignsPage() {
  const { data: user } = useCurrentUser(true);

  return (
    <AppShell
      title="Retention Campaigns"
      subtitle="Budgeted action planning and manager approval workflow activates in Milestone 3 (P11–P12)."
    >
      <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-6">
        <div className="flex flex-wrap items-center gap-2">
          <EvidenceBadge kind="assumed" />
          <EvidenceBadge kind="calculatedScenario" />
        </div>
        <h2 className="mt-3 text-lg font-semibold text-[var(--ink-primary)]">
          Milestone 3 Workspace Preview
        </h2>
        <p className="mt-2 max-w-[70ch] text-sm text-[var(--ink-secondary)]">
          {user?.role === "manager"
            ? "Signed in as Manager: you will have read-only review and approve authority on frozen campaign previews here."
            : "Signed in as Analyst: you will be able to configure budget, assumed gross margin, and action save rates to preview budgeted assignments before manager approval."}
        </p>
        <p className="mt-2 max-w-[70ch] text-xs text-[var(--ink-muted)]">
          {EXPOSURE_LABELS.revenueAtRiskFormula} Save rates, costs, and
          expected campaign net gain will be explicitly badged as assumed or
          calculated scenario outputs.
        </p>

        <div className="mt-5 flex flex-wrap gap-3">
          <Link
            href="/dashboard"
            className="inline-flex h-9 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-sm font-medium text-white hover:bg-[var(--accent-primary-hover)]"
          >
            Return to Dashboard
          </Link>
          <Link
            href="/customers"
            className="inline-flex h-9 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
          >
            Browse Customers
          </Link>
        </div>
      </section>
    </AppShell>
  );
}
