/**
 * Single source of truth for all user-facing honesty, evidence, risk-tier,
 * SHAP direction, and limitation labels in ChurnBrief.
 *
 * Components must import strings from this module rather than retyping them.
 */

export const EVIDENCE_LABELS = {
  predicted: "Predicted",
  assumed: "Assumed, not measured",
  calculatedScenario: "Calculated scenario",
  whatIfSensitivity:
    "Model sensitivity only. Not a causal estimate of what changing a contract or granting a discount would do.",
  simulated: "Synthetic / simulated",
} as const;

export const EXPOSURE_LABELS = {
  revenueAtRiskTitle: "Annualized revenue exposure",
  revenueAtRiskFormula:
    "Calculated as P(churn) x MonthlyCharges x 12 (annualized revenue exposure, not lost profit).",
  revenueAtRiskShort: "Annualized revenue exposure (not profit or causal loss)",
} as const;

export const RISK_TIER_LABELS = {
  high: "High",
  medium: "Medium",
  low: "Low",
} as const;

export const SHAP_LABELS = {
  sectionTitle: "Top Risk Factors (Predicted)",
  fullSectionTitle: "Full 22-Feature Explanation (Predicted)",
  scaleNote:
    "SHAP values show contributions to the raw model score (log-odds), not percentage-point changes in calibrated probability and not causal effects.",
  pushesUp: "Pushes risk up",
  pushesDown: "Pushes risk down",
  neutral: "Neutral contribution",
  logOddsUnit: "log-odds contribution",
  globalImportanceTitle: "Global Feature Importance (mean |SHAP|)",
  globalImportanceNote:
    "Average absolute raw-score (log-odds) impact across evaluated records.",
} as const;

export const PROFILE_LABELS = {
  appearancesTitle: "Appearances across uploaded batches",
  appearancesNote:
    "Snapshot matches sharing this customer ID across uploaded batches; not a behavioral timeline.",
} as const;

export const MODEL_LABELS = {
  snapshotTitle: "Data Snapshot & Generalization Limitations",
  testMetricsNote:
    "Evaluated once on the held-out 20% stratified test split; CV columns summarize 5x3 repeated stratified cross-validation on the 80% development split.",
  calibrationNote:
    "Points closer to the dashed diagonal indicate stronger probability calibration on the untouched test split.",
} as const;

export const ROLE_LABELS = {
  analyst: "Analyst",
  manager: "Manager",
} as const;

export const BATCH_STATUS_LABELS = {
  completed: "Completed",
  scoring: "Scoring",
  queued: "Queued",
  failed: "Failed",
  validation_failed: "Validation failed",
} as const;

export const BATCH_UI_LABELS = {
  uploadLimitsHint:
    "Strict Telco CSV template only (.csv, up to 20 MB and 50,000 rows). Any validation error rejects the entire file with zero customer rows persisted.",
  managerReadOnlyNotice:
    "Manager accounts have read-only access to uploaded batch status and completed dashboards. Uploading CSV batches, viewing row validation reports, and retrying failed jobs require an Analyst account.",
  queuedDelayNotice:
    "This batch has been queued for over 60 seconds. Background reconciliation scans every 60 seconds; verify the Celery worker and Redis are running if scoring does not start.",
  brokerDelayFallback:
    "Batch saved and queued. Background scoring dispatch is delayed and will be retried automatically by reconciliation.",
  dashboardDisabledHint: "Dashboard is available only after scoring completes.",
  pollingActive: "Polling status every 2.5s",
  noCustomersPersisted: "Zero customer rows were persisted from this invalid upload.",
} as const;

export const CAMPAIGN_STATUS_LABELS = {
  draft: "Draft",
  previewed: "Previewed",
  approved: "Approved",
  archived: "Archived",
} as const;

export const COMPARISON_PREVIEW_STATE_LABELS = {
  ready: "Preview ready",
  running: "Preview running",
  missing: "Preview missing",
  stale: "Preview stale",
} as const;

export const CAMPAIGN_LABELS = {
  assumptionsPanelTitle: "Assumptions",
  assumptionsDisclaimer:
    "Save rates, margin, horizon, and all-in per-customer action costs are Assumed, not measured. Expected net gain and budget allocation are Calculated scenarios, never verified causal treatment effects.",
  comparisonDisclaimer:
    "Side-by-side comparison evaluates two completed previews on the same scored batch and pinned model version. Save rates, margin, horizon, and action costs are Assumed, not measured; spend, reach, and net gain are Calculated scenarios.",
  comparisonSelectPrompt:
    "Choose two campaigns on the same completed batch and pinned model version to compare spend, customers reached, action counts, and calculated net gain side by side.",
  comparisonManagerApproveHint:
    "Managers can open either ready campaign below to review frozen customer assignments and approve it through the existing approval flow.",
  actionCostHint:
    "Enter full estimated per-customer campaign cost including any discount value (never derived from action name).",
  greedyHeuristicNote:
    "Deterministic greedy allocation ordered by gain per dollar (zero-cost positive-gain actions first). Heuristic scenario allocation, not a guaranteed global optimum.",
  analystOnlyBuilderNote:
    "Creating, editing, and previewing campaigns require an Analyst account. Manager accounts review frozen previews and approve campaigns.",
  managerApprovalHint:
    "Only a Manager account can approve a previewed campaign (UI hint; enforced by the API).",
  approvedImmutableNote:
    "Approved campaigns and frozen assignments are immutable. Exports use these frozen rows and snapshotted assumptions rather than live catalog defaults.",
  staleConflictPrompt:
    "This campaign changed since the preview was generated. Refresh the campaign and preview again before approving.",
  managerReturnedHint:
    "A manager returned this campaign for revision. Update inputs if needed and run a fresh preview before approval.",
  pilotOutcomeDisclaimer:
    "Observed pilot outcomes track real outreach, offer acceptance, and follow-up churn for an approved snapshot. The bundled IBM Telco dataset is a static benchmark; measuring real retention lift requires pilot follow-up data.",
} as const;

export const SEGMENT_LABELS = {
  pageTitle: "Customer Segments",
  pageSubtitle:
    "Named descriptive groups defined by contract type, tenure, and predicted churn risk on a completed batch.",
  exposureNote:
    "Annualized revenue exposure per segment is P(churn) x MonthlyCharges x 12 (Predicted exposure, not verified lost profit).",
} as const;
