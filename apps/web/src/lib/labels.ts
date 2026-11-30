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
    "Churn probability × monthly charges × 12.",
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
    "Each bar shows how a factor moves the model’s raw score (log-odds). The graph describes the model’s prediction.",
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
    "The model was tested once on the reserved 20% of records. The comparison table summarizes repeated cross-validation on the other 80%.",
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
    "Choose a Telco CSV up to 20 MB and 50,000 rows. Fix any flagged rows before scoring.",
  managerReadOnlyNotice:
    "Managers can review batch status and dashboards. Analysts can upload files, review validation errors, and retry scoring.",
  queuedDelayNotice:
    "Scoring has been queued for over a minute. If it stays queued, check the scoring worker and Redis.",
  brokerDelayFallback:
    "Your batch is saved. Scoring will retry automatically.",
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
    "The preview uses estimated save rates, margin, planning period, and costs to calculate spending and gain.",
  comparisonDisclaimer:
    "Spending, reach, and gain depend on each plan’s assumptions.",
  comparisonSelectPrompt:
    "Choose two campaigns from the same batch and model to compare spending, reach, and estimated gain.",
  comparisonManagerApproveHint:
    "Managers can open a campaign to review its assignments and approve the plan.",
  actionCostHint:
    "Enter the total estimated cost per customer, including any discount.",
  greedyHeuristicNote:
    "Deterministic greedy allocation ordered by gain per dollar (zero-cost positive-gain actions first). Heuristic scenario allocation, not a guaranteed global optimum.",
  analystOnlyBuilderNote:
    "Analysts build and preview campaigns. Managers review and approve them.",
  managerApprovalHint:
    "Only a Manager account can approve a previewed campaign.",
  approvedImmutableNote:
    "Approval locks the plan and its assignments. Exports use the assumptions saved at approval.",
  staleConflictPrompt:
    "This campaign changed since the preview was generated. Refresh the campaign and preview again before approving.",
  managerReturnedHint:
    "Review the manager’s feedback, then run a new preview.",
  pilotOutcomeDisclaimer:
    "Record outreach, offers accepted, and follow-up churn for an approved plan. Measuring lift requires real follow-up data from a pilot.",
} as const;

export const SEGMENT_LABELS = {
  pageTitle: "Customer Segments",
  pageSubtitle:
    "Group customers by contract, time as a customer, and predicted churn risk.",
  exposureNote:
    "Annualized revenue exposure uses each customer’s predicted churn probability × monthly charges × 12.",
} as const;
