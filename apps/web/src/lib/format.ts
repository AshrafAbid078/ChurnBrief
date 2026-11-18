import { RISK_TIER_LABELS } from "./labels";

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
