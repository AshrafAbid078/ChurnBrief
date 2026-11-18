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
