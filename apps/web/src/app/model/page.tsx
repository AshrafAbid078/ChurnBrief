"use client";

import { AppShell } from "@/components/AppShell";
import { CalibrationCurveChart } from "@/components/charts/CalibrationCurveChart";
import { GlobalShapChart } from "@/components/charts/GlobalShapChart";
import { EvidenceBadge } from "@/components/ui/Badges";
import {
  KpiRowSkeleton,
  PanelSkeleton,
  StatePanel,
  formatApiErrorMessage,
} from "@/components/ui/States";
import { useCurrentModel, useCurrentUser } from "@/lib/api/queries";
import type { GlobalShapEntry, ParsedModelMetrics } from "@/lib/api/types";
import {
  formatDateTime,
  formatDecimal,
  formatFeatureName,
  formatSignedLogOdds,
} from "@/lib/format";
import { MODEL_LABELS, SHAP_LABELS } from "@/lib/labels";

export default function ModelInfoPage() {
  const userQuery = useCurrentUser(true);
  const modelQuery = useCurrentModel(userQuery.isSuccess);

  const model = modelQuery.data;
  const metrics = (model?.metrics ?? {}) as ParsedModelMetrics;
  const testMetrics = metrics.test_calibrated;
  const cvDummy = metrics.cv?.dummy;
  const cvLr = metrics.cv?.logistic_regression;
  const cvCb = metrics.cv?.catboost;
  const globalShap = (model?.global_shap ?? []) as unknown as GlobalShapEntry[];

  return (
    <AppShell
      title="Model Card & Evaluation"
      subtitle="See how the current model performed on test data and which factors influenced its predictions most."
      actions={<EvidenceBadge kind="predicted" />}
    >
      {modelQuery.isLoading ? (
        <div className="space-y-6">
          <KpiRowSkeleton />
          <PanelSkeleton />
        </div>
      ) : modelQuery.isError || !model ? (
        (() => {
          const parsed = formatApiErrorMessage(modelQuery.error);
          return (
            <StatePanel
              variant={parsed.isModelMismatch ? "unavailable" : "error"}
              title={parsed.title}
              description={parsed.description}
              onRetry={() => void modelQuery.refetch()}
            />
          );
        })()
      ) : (
        <div className="space-y-6">
          {/* Active bundle identity */}
          <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-[17px] font-semibold text-[var(--ink-primary)]">
                  Active Bundle: {model.name} ({model.version})
                </h2>
                <p className="mt-1 text-xs text-[var(--ink-muted)]">
                  Trained {formatDateTime(model.trained_at)} · Calibration:{" "}
                  {metrics.calibration_selection?.selected_method ?? "Unavailable"}
                </p>
              </div>
              <span className="rounded-full border border-[var(--border-strong)] bg-[var(--accent-soft)] px-3 py-1 font-mono text-xs font-semibold text-[var(--accent-primary)]">
                {model.model_family}
              </span>
            </div>

            <dl className="mt-4 grid grid-cols-1 gap-4 border-t border-[var(--border-subtle)] pt-4 text-xs sm:grid-cols-3">
              <div>
                <dt className="text-[var(--ink-muted)]">Selected Model Family</dt>
                <dd className="mt-1 font-semibold text-[var(--ink-primary)]">
                  {model.model_family}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--ink-muted)]">Source Dataset SHA-256</dt>
                <dd
                  title={model.data_sha256}
                  className="mt-1 truncate font-mono text-[var(--ink-primary)]"
                >
                  {model.data_sha256}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--ink-muted)]">MLflow Run ID</dt>
                <dd className="mt-1 truncate font-mono text-[var(--ink-primary)]">
                  {model.mlflow_run_id ?? "Offline bundle"}
                </dd>
              </div>
            </dl>
          </section>

          {/* Untouched test metrics */}
          <section className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {(
              [
                ["ROC-AUC (Test)", formatDecimal(testMetrics?.roc_auc, 4)],
                ["PR-AUC (Test)", formatDecimal(testMetrics?.pr_auc, 4)],
                ["Brier Score (Test)", formatDecimal(testMetrics?.brier_score, 4)],
                ["ECE (Test)", formatDecimal(testMetrics?.ece, 4)],
                ["Log-Loss (Test)", formatDecimal(testMetrics?.log_loss, 4)],
                [
                  "Top-Decile Lift",
                  testMetrics?.top_decile_lift !== undefined
                    ? `${testMetrics.top_decile_lift.toFixed(2)}x`
                    : "—",
                ],
                [
                  "Recall @ Top 10%",
                  testMetrics?.recall_at_top_10_pct !== undefined
                    ? `${(testMetrics.recall_at_top_10_pct * 100).toFixed(1)}%`
                    : "—",
                ],
                [
                  "Recall @ Top 20%",
                  testMetrics?.recall_at_top_20_pct !== undefined
                    ? `${(testMetrics.recall_at_top_20_pct * 100).toFixed(1)}%`
                    : "—",
                ],
              ] as const
            ).map(([label, val]) => (
              <article
                key={label}
                className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-4"
              >
                <span className="text-xs font-medium text-[var(--ink-muted)]">
                  {label}
                </span>
                <p className="mt-1.5 text-xl font-semibold tabular-nums text-[var(--ink-primary)]">
                  {val}
                </p>
              </article>
            ))}
          </section>

          {/* Baseline & CV comparison */}
          <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
            <div className="border-b border-[var(--border-subtle)] px-5 py-4">
              <h2 className="text-[17px] font-semibold text-[var(--ink-primary)]">
                Cross-Validation Model Comparison (5x3 Stratified)
              </h2>
              <p className="mt-1 max-w-[75ch] text-xs text-[var(--ink-muted)]">
                {MODEL_LABELS.testMetricsNote}
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] text-[var(--ink-muted)]">
                    <th className="px-4 py-3 font-semibold">Candidate Model</th>
                    <th className="px-4 py-3 text-right font-semibold">
                      ROC-AUC (mean +/- std)
                    </th>
                    <th className="px-4 py-3 text-right font-semibold">
                      PR-AUC (mean +/- std)
                    </th>
                    <th className="px-4 py-3 text-right font-semibold">
                      Brier (mean +/- std)
                    </th>
                    <th className="px-4 py-3 text-right font-semibold">
                      Log-Loss (mean)
                    </th>
                    <th className="px-4 py-3 text-right font-semibold">
                      Fold Latency
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)] tabular-nums">
                  {(
                    [
                      {
                        name: "CatBoost (Selected)",
                        entry: cvCb,
                        selected: model.model_family === "catboost",
                      },
                      {
                        name: "Logistic Regression",
                        entry: cvLr,
                        selected: model.model_family === "logistic_regression",
                      },
                      {
                        name: "Dummy Prior Baseline",
                        entry: cvDummy,
                        selected: false,
                      },
                    ] as const
                  ).map((row) => {
                    const summary = row.entry?.summary;
                    return (
                      <tr
                        key={row.name}
                        className={
                          row.selected ? "bg-[var(--accent-soft)]" : "hover:bg-[var(--bg-hover)]"
                        }
                      >
                        <td className="px-4 py-3 font-semibold text-[var(--ink-primary)]">
                          {row.name}
                        </td>
                        <td className="px-4 py-3 text-right text-[var(--ink-secondary)]">
                          {formatDecimal(summary?.roc_auc?.mean, 4)} +/-{" "}
                          {formatDecimal(summary?.roc_auc?.std, 4)}
                        </td>
                        <td className="px-4 py-3 text-right text-[var(--ink-secondary)]">
                          {formatDecimal(summary?.pr_auc?.mean, 4)} +/-{" "}
                          {formatDecimal(summary?.pr_auc?.std, 4)}
                        </td>
                        <td className="px-4 py-3 text-right text-[var(--ink-secondary)]">
                          {formatDecimal(summary?.brier_score?.mean, 4)} +/-{" "}
                          {formatDecimal(summary?.brier_score?.std, 4)}
                        </td>
                        <td className="px-4 py-3 text-right text-[var(--ink-secondary)]">
                          {formatDecimal(summary?.log_loss?.mean, 4)}
                        </td>
                        <td className="px-4 py-3 text-right text-[var(--ink-muted)]">
                          {row.entry?.mean_inference_ms !== undefined
                            ? `${row.entry.mean_inference_ms.toFixed(2)} ms`
                            : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {metrics.selection?.rationale && (
              <p className="border-t border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-5 py-3 text-xs text-[var(--ink-secondary)]">
                <strong>Selection rationale:</strong> {metrics.selection.rationale}
              </p>
            )}
          </section>

          {/* Calibration & Global SHAP */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <CalibrationCurveChart curve={testMetrics?.calibration_curve} />
            <GlobalShapChart entries={globalShap} />
          </div>

          {/* Complete Global SHAP table */}
          <section className="overflow-hidden rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-surface)]">
            <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-5 py-3 text-xs font-semibold text-[var(--ink-secondary)]">
              All {globalShap.length} Features Ranked by Mean |SHAP| ({SHAP_LABELS.logOddsUnit})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[500px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-muted)]">
                    <th className="px-4 py-2.5 font-semibold">Rank</th>
                    <th className="px-4 py-2.5 font-semibold">Feature</th>
                    <th className="px-4 py-2.5 text-right font-semibold">
                      Mean |SHAP| (log-odds)
                    </th>
                    <th className="px-4 py-2.5 text-right font-semibold">
                      Signed Mean SHAP
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)] tabular-nums">
                  {[...globalShap]
                    .sort((a, b) => b.mean_abs_shap - a.mean_abs_shap)
                    .map((item, idx) => (
                      <tr key={item.feature} className="hover:bg-[var(--bg-hover)]">
                        <td className="px-4 py-2 text-[var(--ink-muted)]">
                          {idx + 1}
                        </td>
                        <td className="px-4 py-2 font-medium text-[var(--ink-primary)]">
                          {formatFeatureName(item.feature)}
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-[var(--ink-primary)]">
                          {item.mean_abs_shap.toFixed(4)}
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-[var(--ink-secondary)]">
                          {formatSignedLogOdds(item.mean_shap)}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* Static snapshot & non-causal limitations */}
          <section className="rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-chrome)] p-5">
            <h2 className="text-[17px] font-semibold text-[var(--ink-secondary)]">
              {MODEL_LABELS.snapshotTitle}
            </h2>
            <ul className="mt-3 max-w-[75ch] list-disc space-y-1.5 pl-5 text-sm text-[var(--ink-primary)]">
              {model.limitations.map((limitation) => (
                <li key={limitation}>{limitation}</li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </AppShell>
  );
}
