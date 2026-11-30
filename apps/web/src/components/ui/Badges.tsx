import {
  getBatchStatusStyle,
  getCampaignStatusStyle,
  getRiskTierStyle,
  type RiskTier,
} from "@/lib/format";
import { EVIDENCE_LABELS, ROLE_LABELS } from "@/lib/labels";
import type { UserRole } from "@/lib/api/types";

export function RiskTierBadge({
  tier,
}: {
  tier: RiskTier | null | undefined;
}) {
  const { label, className } = getRiskTierStyle(tier);
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${className}`}
    >
      {label}
    </span>
  );
}

export type EvidenceKind =
  | "predicted"
  | "assumed"
  | "calculatedScenario"
  | "simulated";

export function EvidenceBadge({ kind }: { kind: EvidenceKind }) {
  const label = EVIDENCE_LABELS[kind];
  const tone =
    kind === "predicted"
      ? "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
      : "border-[var(--border-strong)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)]";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium tracking-tight ${tone}`}
    >
      {label}
    </span>
  );
}

export function RoleBadge({ role }: { role: UserRole }) {
  const label = ROLE_LABELS[role] ?? role;
  return (
    <span className="inline-flex items-center rounded-full border border-[var(--border-strong)] bg-[var(--bg-chrome)] px-2.5 py-0.5 text-xs font-medium text-[var(--ink-secondary)]">
      {label}
    </span>
  );
}

export function BatchStatusBadge({ status }: { status: string }) {
  const { label, className, dotClassName } = getBatchStatusStyle(status);
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${className}`}
    >
      <span
        className={`h-1.5 w-1.5 shrink-0 rounded-full ${dotClassName}`}
        aria-hidden="true"
      />
      <span>{label}</span>
    </span>
  );
}

export function CampaignStatusBadge({ status }: { status: string }) {
  const { label, className, dotClassName } = getCampaignStatusStyle(status);
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${className}`}
    >
      <span
        className={`h-1.5 w-1.5 shrink-0 rounded-full ${dotClassName}`}
        aria-hidden="true"
      />
      <span>{label}</span>
    </span>
  );
}
