import {
  BATCH_STATUS_LABELS,
  CAMPAIGN_STATUS_LABELS,
  COMPARISON_PREVIEW_STATE_LABELS,
  RISK_TIER_LABELS,
} from "./labels";

export type RiskTier = "high" | "medium" | "low";

const currencyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 2,
});

const compactCurrencyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

const integerFormatter = new Intl.NumberFormat("en-US");

const dateTimeFormatter = new Intl.DateTimeFormat("en-US", {
  year: "numeric",
  month: "short",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

const dateOnlyFormatter = new Intl.DateTimeFormat("en-US", {
  year: "numeric",
  month: "short",
  day: "2-digit",
});

export function formatProbability(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${(value * 100).toFixed(1)}%`;
}

export function formatDecimal(
  value: number | null | undefined,
  digits = 4
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return value.toFixed(digits);
}

export function formatSignedLogOdds(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(4)}`;
}

export function formatCurrency(
  value: number | null | undefined,
  compact = false
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return compact
    ? compactCurrencyFormatter.format(value)
    : currencyFormatter.format(value);
}

export function formatInteger(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return integerFormatter.format(value);
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return dateTimeFormatter.format(date);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return dateOnlyFormatter.format(date);
}

export function formatFeatureName(feature: string): string {
  const map: Record<string, string> = {
    tenure: "Tenure (months)",
    MonthlyCharges: "Monthly charges",
    TotalCharges: "Total charges",
    SeniorCitizen: "Senior citizen",
    PhoneService: "Phone service",
    MultipleLines: "Multiple lines",
    InternetService: "Internet service",
    OnlineSecurity: "Online security",
    OnlineBackup: "Online backup",
    DeviceProtection: "Device protection",
    TechSupport: "Tech support",
    StreamingTV: "Streaming TV",
    StreamingMovies: "Streaming movies",
    PaperlessBilling: "Paperless billing",
    PaymentMethod: "Payment method",
    avg_monthly_spend_to_date: "Avg monthly spend to date",
    charge_delta_vs_avg: "Current minus avg charge",
    addon_service_count: "Active add-on count",
    is_month_to_month: "Month-to-month flag",
    is_electronic_check: "Electronic check flag",
  };
  return map[feature] ?? feature;
}

export function getRiskTierStyle(tier: RiskTier | null | undefined): {
  label: string;
  className: string;
} {
  switch (tier) {
    case "high":
      return {
        label: RISK_TIER_LABELS.high,
        className: "border-[#fca5a5] bg-[#fef2f2] text-[#991b1b]",
      };
    case "medium":
      return {
        label: RISK_TIER_LABELS.medium,
        className: "border-[#fcd34d] bg-[#fffbeb] text-[#92400e]",
      };
    case "low":
      return {
        label: RISK_TIER_LABELS.low,
        className: "border-[#86efac] bg-[#f0fdf4] text-[#166534]",
      };
    default:
      return {
        label: "Unscored",
        className: "border-[#cbd5e1] bg-[#f1f5f9] text-[#334155]",
      };
  }
}

export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "0 B";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function getBatchStatusStyle(status: string): {
  label: string;
  className: string;
  dotClassName: string;
} {
  switch (status) {
    case "completed":
      return {
        label: BATCH_STATUS_LABELS.completed,
        className: "border-[#86efac] bg-[#f0fdf4] text-[#166534]",
        dotClassName: "bg-[#15803d]",
      };
    case "scoring":
      return {
        label: BATCH_STATUS_LABELS.scoring,
        className: "border-[#93c5fd] bg-[#eff6ff] text-[#1e40af]",
        dotClassName: "bg-[#1d4ed8]",
      };
    case "queued":
      return {
        label: BATCH_STATUS_LABELS.queued,
        className: "border-[#fcd34d] bg-[#fffbeb] text-[#92400e]",
        dotClassName: "bg-[#d97706]",
      };
    case "failed":
      return {
        label: BATCH_STATUS_LABELS.failed,
        className: "border-[#fca5a5] bg-[#fef2f2] text-[#991b1b]",
        dotClassName: "bg-[#b91c1c]",
      };
    case "validation_failed":
      return {
        label: BATCH_STATUS_LABELS.validation_failed,
        className: "border-[#fda4af] bg-[#fff1f2] text-[#9f1239]",
        dotClassName: "bg-[#be123c]",
      };
    default:
      return {
        label: status,
        className: "border-[#cbd5e1] bg-[#f1f5f9] text-[#334155]",
        dotClassName: "bg-[#64748b]",
      };
  }
}

export function formatPercent(
  value: number | null | undefined,
  digits = 1
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${(value * 100).toFixed(digits)}%`;
}

export function getCampaignStatusStyle(status: string): {
  label: string;
  className: string;
  dotClassName: string;
} {
  switch (status) {
    case "draft":
      return {
        label: CAMPAIGN_STATUS_LABELS.draft,
        className: "border-[#cbd5e1] bg-[#f8fafc] text-[#334155]",
        dotClassName: "bg-[#64748b]",
      };
    case "previewed":
      return {
        label: CAMPAIGN_STATUS_LABELS.previewed,
        className: "border-[#93c5fd] bg-[#eff6ff] text-[#1e40af]",
        dotClassName: "bg-[#1d4ed8]",
      };
    case "approved":
      return {
        label: CAMPAIGN_STATUS_LABELS.approved,
        className: "border-[#86efac] bg-[#f0fdf4] text-[#166534]",
        dotClassName: "bg-[#15803d]",
      };
    case "archived":
      return {
        label: CAMPAIGN_STATUS_LABELS.archived,
        className: "border-[#fcd34d] bg-[#fffbeb] text-[#92400e]",
        dotClassName: "bg-[#d97706]",
      };
    default:
      return {
        label: status,
        className: "border-[#cbd5e1] bg-[#f1f5f9] text-[#334155]",
        dotClassName: "bg-[#64748b]",
      };
  }
}

export function formatSignedCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  if (Object.is(value, -0) || value === 0) {
    return currencyFormatter.format(0);
  }
  const sign = value > 0 ? "+" : "-";
  return `${sign}${currencyFormatter.format(Math.abs(value))}`;
}

export function formatSignedInteger(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  if (value === 0) {
    return "0";
  }
  const sign = value > 0 ? "+" : "-";
  return `${sign}${integerFormatter.format(Math.abs(value))}`;
}

export function formatSignedDecimal(
  value: number | null | undefined,
  digits = 2
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  if (Object.is(value, -0) || Math.abs(value) < 10 ** -(digits + 1)) {
    return (0).toFixed(digits);
  }
  const sign = value > 0 ? "+" : "-";
  return `${sign}${Math.abs(value).toFixed(digits)}`;
}

export function getComparisonPreviewStateStyle(state: string): {
  label: string;
  className: string;
} {
  switch (state) {
    case "ready":
      return {
        label: COMPARISON_PREVIEW_STATE_LABELS.ready,
        className: "border-[#86efac] bg-[#f0fdf4] text-[#166534]",
      };
    case "running":
      return {
        label: COMPARISON_PREVIEW_STATE_LABELS.running,
        className: "border-[#93c5fd] bg-[#eff6ff] text-[#1e40af]",
      };
    case "missing":
      return {
        label: COMPARISON_PREVIEW_STATE_LABELS.missing,
        className: "border-[#fcd34d] bg-[#fffbeb] text-[#92400e]",
      };
    case "stale":
      return {
        label: COMPARISON_PREVIEW_STATE_LABELS.stale,
        className: "border-[#fca5a5] bg-[#fef2f2] text-[#991b1b]",
      };
    default:
      return {
        label: state,
        className: "border-[#cbd5e1] bg-[#f1f5f9] text-[#334155]",
      };
  }
}
