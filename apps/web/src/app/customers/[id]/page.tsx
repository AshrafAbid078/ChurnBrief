"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ShapBarChart } from "@/components/charts/ShapBarChart";
import { EvidenceBadge, RiskTierBadge } from "@/components/ui/Badges";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import {
  useCustomerExplanation,
  useCustomerProfile,
} from "@/lib/api/queries";
import {
  formatCurrency,
  formatDateTime,
  formatFeatureName,
  formatInteger,
  formatProbability,
  formatSignedLogOdds,
} from "@/lib/format";
import {
  EXPOSURE_LABELS,
  PROFILE_LABELS,
  SHAP_LABELS,
} from "@/lib/labels";

export default function CustomerDetailPage() {
  const params = useParams<{ id: string }>();
  const customerId = typeof params?.id === "string" ? params.id : null;
  const [showAll22, setShowAll22] = useState(true);

  const profileQuery = useCustomerProfile(customerId);
  const explanationQuery = useCustomerExplanation(
    customerId,
    profileQuery.isSuccess
  );

  const profile = profileQuery.data;
  const explanation = explanationQuery.data;

  const activeFactors =
    showAll22 && explanation?.factors
      ? explanation.factors
      : (profile?.top_factors ?? []);

  return (
    <AppShell
      title={
        profile ? `Customer ${profile.external_id}` : "Customer Risk Profile"
      }
      subtitle="Calibrated churn prediction, annualized revenue exposure, SHAP raw log-odds drivers, and cross-batch snapshot appearances."
      actions={
        profile ? (
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href={`/customers?batch_id=${profile.batch_id}`}
              className="inline-flex h-9 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
            >
              Back to Customers
            </Link>
            <Link
              href={`/dashboard?batch_id=${profile.batch_id}`}
              className="inline-flex h-9 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
            >
              Batch Dashboard
            </Link>
          </div>
        ) : undefined
      }
    >
      {profileQuery.isLoading ? (
        <div className="space-y-6">
          <KpiRowSkeleton />
          <PanelSkeleton height="h-96" />
        </div>
      ) : profileQuery.isError || !profile ? (
        (() => {
          const parsed = formatApiErrorMessage(profileQuery.error);
          return (
            <StatePanel
              variant={parsed.isModelMismatch ? "unavailable" : "error"}
              title={parsed.title}
              description={parsed.description}
              onRetry={() => void profileQuery.refetch()}
              action={
                <Link
                  href="/customers"
                  className="inline-flex h-9 items-center rounded-[6px] bg-[var(--accent-primary)] px-3.5 text-sm font-medium text-white hover:bg-[var(--accent-primary-hover)]"
                >
                  Browse all customers
                </Link>
              }
            />
          );
        })()
      ) : (
        <div className="space-y-6">
          {/* Prediction summary row */}
          <section
            aria-label="Customer prediction summary"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
          >
            <article className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  Churn Probability
                </span>
                <EvidenceBadge kind="predicted" />
              </div>
              <p className="mt-2 text-[26px] font-semibold tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                {formatProbability(profile.churn_probability)}
              </p>
              <p className="mt-1.5 text-xs tabular-nums text-[var(--ink-muted)]">
                Raw score (log-odds): {formatSignedLogOdds(profile.raw_score)}
              </p>
            </article>

            <article className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  Risk Tier
                </span>
                <EvidenceBadge kind="predicted" />
              </div>
              <div className="mt-3">
                <RiskTierBadge tier={profile.risk_tier} />
              </div>
              <p className="mt-2.5 text-xs text-[var(--ink-muted)]">
                Model {profile.model_version} · Scored{" "}
                {formatDateTime(profile.scored_at)}
              </p>
            </article>

            <article className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  {EXPOSURE_LABELS.revenueAtRiskTitle}
                </span>
                <EvidenceBadge kind="predicted" />
              </div>
              <p className="mt-2 text-[26px] font-semibold tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                {formatCurrency(profile.revenue_at_risk)}
              </p>
              <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
                {EXPOSURE_LABELS.revenueAtRiskFormula}
              </p>
            </article>

            <article className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4">
              <span className="text-xs font-medium text-[var(--ink-muted)]">
                Billing Snapshot
              </span>
              <p className="mt-2 text-[26px] font-semibold tracking-[-0.02em] tabular-nums text-[var(--ink-primary)]">
                {formatCurrency(profile.monthly_charges)}
                <span className="text-sm font-normal text-[var(--ink-muted)]">
                  /mo
                </span>
              </p>
              <p className="mt-1.5 text-xs text-[var(--ink-muted)]">
                {profile.contract ?? "—"} ·{" "}
                {formatInteger(profile.tenure)}{" "}
                {profile.tenure === 1 ? "month" : "months"} tenure
                {profile.churn_label !== null
                  ? ` · Observed label: ${profile.churn_label ? "Churned" : "Retained"}`
                  : ""}
              </p>
            </article>
          </section>

          {/* Explanation section */}
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowAll22(false)}
                  className={`inline-flex h-8 items-center rounded-[6px] border px-3 text-xs font-medium transition-colors duration-150 ${
                    !showAll22
                      ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
                      : "border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]"
                  }`}
                >
                  Top 5 stored factors
                </button>
                <button
                  type="button"
                  onClick={() => setShowAll22(true)}
                  className={`inline-flex h-8 items-center rounded-[6px] border px-3 text-xs font-medium transition-colors duration-150 ${
                    showAll22
                      ? "border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--accent-primary)]"
                      : "border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]"
                  }`}
                >
                  All 22 model features
                </button>
              </div>

              {explanation && (
                <span className="text-xs tabular-nums text-[var(--ink-muted)]">
                  Base log-odds {formatSignedLogOdds(explanation.base_value)} →
                  Raw score {formatSignedLogOdds(explanation.raw_score)} (
                  {explanation.model_family})
                </span>
              )}
            </div>

            {explanationQuery.isError && showAll22 && (
              <StatePanel
                variant="unavailable"
                title="Live 22-feature explanation unavailable"
                description={`${formatApiErrorMessage(explanationQuery.error).description} Showing the 5 stored prediction factors below instead.`}
              />
            )}

            <ShapBarChart
              title={
                showAll22 && explanation?.factors
                  ? SHAP_LABELS.fullSectionTitle
                  : SHAP_LABELS.sectionTitle
              }
              factors={activeFactors}
            />

            {/* Accessible tabular breakdown */}
            <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
              <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-4 py-3 text-xs font-semibold text-[var(--ink-secondary)]">
                Exact SHAP Log-Odds Breakdown ({activeFactors.length} features)
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[540px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-muted)]">
                      <th className="px-4 py-2.5 font-semibold">Feature</th>
                      <th className="px-4 py-2.5 font-semibold">Customer Value</th>
                      <th className="px-4 py-2.5 font-semibold">Direction</th>
                      <th className="px-4 py-2.5 text-right font-semibold">
                        Raw Score ({SHAP_LABELS.logOddsUnit})
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {[...activeFactors]
                      .sort((a, b) => Math.abs(b.shap) - Math.abs(a.shap))
                      .map((factor) => {
                        const pushesUp = factor.shap > 0;
                        const pushesDown = factor.shap < 0;
                        return (
                          <tr
                            key={factor.feature}
                            className="hover:bg-[var(--bg-hover)]"
                          >
                            <td className="px-4 py-2 font-medium text-[var(--ink-primary)]">
                              {formatFeatureName(factor.feature)}
                            </td>
                            <td className="px-4 py-2 font-mono text-[var(--ink-secondary)]">
                              {String(factor.value)}
                            </td>
                            <td className="px-4 py-2">
                              <span
                                className={
                                  pushesUp
                                    ? "font-medium text-[#991b1b]"
                                    : pushesDown
                                      ? "font-medium text-[#0f766e]"
                                      : "text-[var(--ink-muted)]"
                                }
                              >
                                {pushesUp
                                  ? SHAP_LABELS.pushesUp
                                  : pushesDown
                                    ? SHAP_LABELS.pushesDown
                                    : SHAP_LABELS.neutral}
                              </span>
                            </td>
                            <td className="px-4 py-2 text-right font-mono tabular-nums text-[var(--ink-primary)]">
                              {formatSignedLogOdds(factor.shap)}
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          {/* Customer attributes & Cross-batch appearances */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5 lg:col-span-7">
              <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                Account & Service Attributes
              </h2>
              <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
                {(
                  [
                    ["Gender", profile.gender],
                    [
                      "Senior Citizen",
                      profile.senior_citizen === 1
                        ? "Yes (1)"
                        : profile.senior_citizen === 0
                          ? "No (0)"
                          : "—",
                    ],
                    ["Partner", profile.partner],
                    ["Dependents", profile.dependents],
                    [
                      "Tenure",
                      `${formatInteger(profile.tenure)} ${profile.tenure === 1 ? "month" : "months"}`,
                    ],
                    ["Contract", profile.contract],
                    ["Paperless Billing", profile.paperless_billing],
                    ["Payment Method", profile.payment_method],
                    ["Phone Service", profile.phone_service],
                    ["Multiple Lines", profile.multiple_lines],
                    ["Internet Service", profile.internet_service],
                    ["Online Security", profile.online_security],
                    ["Online Backup", profile.online_backup],
                    ["Device Protection", profile.device_protection],
                    ["Tech Support", profile.tech_support],
                    ["Streaming TV", profile.streaming_tv],
                    ["Streaming Movies", profile.streaming_movies],
                    ["Total Charges", formatCurrency(profile.total_charges)],
                  ] as const
                ).map(([label, val]) => (
                  <div
                    key={label}
                    className="flex items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-2"
                  >
                    <dt className="text-xs text-[var(--ink-muted)]">{label}</dt>
                    <dd className="text-right text-xs font-medium text-[var(--ink-primary)]">
                      {val ?? "—"}
                    </dd>
                  </div>
                ))}
              </dl>
            </section>

            <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5 lg:col-span-5">
              <h2 className="text-[17px] font-semibold tracking-[-0.015em] text-[var(--ink-primary)]">
                {PROFILE_LABELS.appearancesTitle}
              </h2>
              <p className="mt-1 text-xs text-[var(--ink-muted)]">
                {PROFILE_LABELS.appearancesNote}
              </p>

              <div className="mt-4 space-y-2.5">
                {profile.appearances_across_batches.map((appearance) => {
                  const isCurrent = appearance.customer_id === profile.id;
                  return (
                    <div
                      key={appearance.customer_id}
                      className={`rounded-[8px] border p-3 ${
                        isCurrent
                          ? "border-[var(--accent-primary)] bg-[var(--accent-soft)]"
                          : "border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="text-xs font-semibold text-[var(--ink-primary)]">
                            {appearance.filename}
                            {isCurrent ? " (current)" : ""}
                          </div>
                          <div className="mt-0.5 text-[11px] text-[var(--ink-muted)]">
                            {formatDateTime(appearance.created_at)} ·{" "}
                            {appearance.model_version ?? "unscored"}
                          </div>
                        </div>
                        {appearance.risk_tier && (
                          <RiskTierBadge tier={appearance.risk_tier} />
                        )}
                      </div>
                      <div className="mt-2 flex items-center justify-between text-xs tabular-nums">
                        <span className="text-[var(--ink-secondary)]">
                          Predicted:{" "}
                          <strong className="text-[var(--ink-primary)]">
                            {formatProbability(appearance.churn_probability)}
                          </strong>
                        </span>
                        {!isCurrent && (
                          <Link
                            href={`/customers/${appearance.customer_id}`}
                            className="font-semibold text-[var(--accent-primary)] hover:underline"
                          >
                            View snapshot
                          </Link>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>
        </div>
      )}
    </AppShell>
  );
}
