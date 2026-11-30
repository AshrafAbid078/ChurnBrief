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
        className: "risk-badge risk-badge-high",
      };
    case "medium":
      return {
        label: RISK_TIER_LABELS.medium,
        className: "risk-badge risk-badge-medium",
      };
    case "low":
      return {
        label: RISK_TIER_LABELS.low,
        className: "risk-badge risk-badge-low",
      };
    default:
      return {
        label: "Unscored",
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]",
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
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]",
        dotClassName: "bg-[var(--ink-primary)]",
      };
    case "scoring":
      return {
        label: BATCH_STATUS_LABELS.scoring,
        className: "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--accent-primary)]",
        dotClassName: "bg-[var(--ink-primary)]",
      };
    case "queued":
      return {
        label: BATCH_STATUS_LABELS.queued,
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]",
        dotClassName: "bg-[var(--ink-muted)]",
      };
    case "failed":
      return {
        label: BATCH_STATUS_LABELS.failed,
        className: "border-[var(--control-border)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]",
        dotClassName: "bg-[var(--ink-primary)]",
      };
    case "validation_failed":
      return {
        label: BATCH_STATUS_LABELS.validation_failed,
        className: "border-[var(--control-border)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]",
        dotClassName: "bg-[var(--ink-primary)]",
      };
    default:
      return {
        label: status,
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]",
        dotClassName: "bg-[var(--ink-muted)]",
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
        className: "border-[var(--border-strong)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)]",
        dotClassName: "bg-[var(--ink-muted)]",
      };
    case "previewed":
      return {
        label: CAMPAIGN_STATUS_LABELS.previewed,
        className: "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--accent-primary)]",
        dotClassName: "bg-[var(--ink-primary)]",
      };
    case "approved":
      return {
        label: CAMPAIGN_STATUS_LABELS.approved,
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]",
        dotClassName: "bg-[var(--ink-primary)]",
      };
    case "archived":
      return {
        label: CAMPAIGN_STATUS_LABELS.archived,
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]",
        dotClassName: "bg-[var(--ink-muted)]",
      };
    default:
      return {
        label: status,
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]",
        dotClassName: "bg-[var(--ink-muted)]",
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
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]",
      };
    case "running":
      return {
        label: COMPARISON_PREVIEW_STATE_LABELS.running,
        className: "border-[var(--border-strong)] bg-[var(--accent-soft)] text-[var(--accent-primary)]",
      };
    case "missing":
      return {
        label: COMPARISON_PREVIEW_STATE_LABELS.missing,
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]",
      };
    case "stale":
      return {
        label: COMPARISON_PREVIEW_STATE_LABELS.stale,
        className: "border-[var(--control-border)] bg-[var(--bg-chrome)] text-[var(--ink-primary)]",
      };
    default:
      return {
        label: state,
        className: "border-[var(--border-strong)] bg-[var(--bg-chrome)] text-[var(--ink-secondary)]",
      };
  }
}
