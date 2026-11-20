import type { EligibilityOp, EligibilityRuleSchema } from "@/lib/api/types";

export type EligibilityFieldKind = "categorical" | "binary" | "integer" | "decimal";

export interface EligibilityFieldMeta {
  field: string;
  label: string;
  kind: EligibilityFieldKind;
  allowedOps: readonly EligibilityOp[];
  options?: readonly (string | number)[];
  min?: number;
  max?: number;
  step?: string;
}

const CATEGORICAL_OPS: readonly EligibilityOp[] = ["eq", "neq", "in"];
const NUMERIC_OPS: readonly EligibilityOp[] = [
  "eq",
  "neq",
  "in",
  "gte",
  "lte",
  "between",
];

const YES_NO = ["Yes", "No"] as const;
const INTERNET_ADDON = ["Yes", "No", "No internet service"] as const;

export const ELIGIBILITY_OP_LABELS: Record<EligibilityOp, string> = {
  eq: "equals",
  neq: "not equals",
  in: "is one of",
  gte: "at least (>=)",
  lte: "at most (<=)",
  between: "between (inclusive)",
};

export const ELIGIBILITY_FIELDS: readonly EligibilityFieldMeta[] = [
  {
    field: "Contract",
    label: "Contract",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: ["Month-to-month", "One year", "Two year"],
  },
  {
    field: "probability",
    label: "Predicted churn probability",
    kind: "decimal",
    allowedOps: NUMERIC_OPS,
    min: 0,
    max: 1,
    step: "0.01",
  },
  {
    field: "MonthlyCharges",
    label: "Monthly charges ($)",
    kind: "decimal",
    allowedOps: NUMERIC_OPS,
    min: 0,
    max: 500,
    step: "1",
  },
  {
    field: "tenure",
    label: "Tenure (months)",
    kind: "integer",
    allowedOps: NUMERIC_OPS,
    min: 0,
    max: 120,
    step: "1",
  },
  {
    field: "InternetService",
    label: "Internet service",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: ["Fiber optic", "DSL", "No"],
  },
  {
    field: "PaymentMethod",
    label: "Payment method",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: [
      "Electronic check",
      "Mailed check",
      "Bank transfer (automatic)",
      "Credit card (automatic)",
    ],
  },
  {
    field: "TechSupport",
    label: "Tech support",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: INTERNET_ADDON,
  },
  {
    field: "OnlineSecurity",
    label: "Online security",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: INTERNET_ADDON,
  },
  {
    field: "TotalCharges",
    label: "Total charges ($)",
    kind: "decimal",
    allowedOps: NUMERIC_OPS,
    min: 0,
    step: "10",
  },
  {
    field: "SeniorCitizen",
    label: "Senior citizen",
    kind: "binary",
    allowedOps: CATEGORICAL_OPS,
    options: [0, 1],
  },
  {
    field: "PaperlessBilling",
    label: "Paperless billing",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: YES_NO,
  },
  {
    field: "Partner",
    label: "Partner",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: YES_NO,
  },
  {
    field: "Dependents",
    label: "Dependents",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: YES_NO,
  },
  {
    field: "PhoneService",
    label: "Phone service",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: YES_NO,
  },
  {
    field: "MultipleLines",
    label: "Multiple lines",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: ["Yes", "No", "No phone service"],
  },
  {
    field: "OnlineBackup",
    label: "Online backup",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: INTERNET_ADDON,
  },
  {
    field: "DeviceProtection",
    label: "Device protection",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: INTERNET_ADDON,
  },
  {
    field: "StreamingTV",
    label: "Streaming TV",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: INTERNET_ADDON,
  },
  {
    field: "StreamingMovies",
    label: "Streaming movies",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: INTERNET_ADDON,
  },
  {
    field: "gender",
    label: "Gender",
    kind: "categorical",
    allowedOps: CATEGORICAL_OPS,
    options: ["Female", "Male"],
  },
];

export function getEligibilityFieldMeta(field: string): EligibilityFieldMeta {
  return (
    ELIGIBILITY_FIELDS.find((entry) => entry.field === field) ??
    ELIGIBILITY_FIELDS[0]
  );
}

export function defaultRuleForField(field: string): EligibilityRuleSchema {
  const meta = getEligibilityFieldMeta(field);
  if (meta.kind === "categorical" && meta.options && meta.options.length > 0) {
    return { field: meta.field, op: "eq", value: String(meta.options[0]) };
  }
  if (meta.kind === "binary") {
    return { field: meta.field, op: "eq", value: 1 };
  }
  if (meta.field === "probability") {
    return { field: meta.field, op: "gte", value: "0.5" };
  }
  if (meta.field === "tenure") {
    return { field: meta.field, op: "gte", value: 6 };
  }
  return { field: meta.field, op: "gte", value: "50" };
}

export function formatEligibilityRule(rule: Record<string, unknown>): string {
  const field = typeof rule.field === "string" ? rule.field : "field";
  const op = typeof rule.op === "string" ? rule.op : "eq";
  const value = rule.value;
  const meta = ELIGIBILITY_FIELDS.find((item) => item.field === field);
  const label = meta?.label ?? field;
  const opLabel =
    op in ELIGIBILITY_OP_LABELS
      ? ELIGIBILITY_OP_LABELS[op as EligibilityOp]
      : op;

  if (op === "between" && Array.isArray(value) && value.length === 2) {
    return `${label} between ${String(value[0])} and ${String(value[1])}`;
  }
  if (op === "in" && Array.isArray(value)) {
    return `${label} in [${value.map(String).join(", ")}]`;
  }
  return `${label} ${opLabel} ${String(value ?? "")}`;
}
