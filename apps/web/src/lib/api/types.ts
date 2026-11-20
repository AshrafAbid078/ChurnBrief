import type { components } from "./schema";

export type UserRole = components["schemas"]["UserRole"];
export type UserResponse = components["schemas"]["UserResponse"];
export type LoginRequest = components["schemas"]["LoginRequest"];

export type BatchItemResponse = components["schemas"]["BatchItemResponse"];
export type BatchListResponse = components["schemas"]["BatchListResponse"];
export type BatchSummaryResponse = components["schemas"]["BatchSummaryResponse"];
export type BatchUploadResponse = components["schemas"]["BatchUploadResponse"];
export type BatchErrorReportResponse =
  components["schemas"]["BatchErrorReportResponse"];
export type ValidationErrorItemSchema =
  components["schemas"]["ValidationErrorItemSchema"];
export type HistogramBin = components["schemas"]["HistogramBin"];
export type ContractExposureItem =
  components["schemas"]["ContractExposureItem"];
export type TopRiskCustomerItem = components["schemas"]["TopRiskCustomerItem"];

export type ShapFactorItem = components["schemas"]["ShapFactorItem"];
export type CustomerListItem = components["schemas"]["CustomerListItem"];
export type CustomerListResponse = components["schemas"]["CustomerListResponse"];
export type CustomerProfileResponse =
  components["schemas"]["CustomerProfileResponse"];
export type BatchAppearanceItem = components["schemas"]["BatchAppearanceItem"];
export type CustomerExplanationResponse =
  components["schemas"]["CustomerExplanationResponse"];

export type ModelInfoResponse = components["schemas"]["ModelInfoResponse"];

export type ActionCatalogCreateRequest =
  components["schemas"]["ActionCatalogCreateRequest"];
export type ActionCatalogItemResponse =
  components["schemas"]["ActionCatalogItemResponse"];
export type ActionCatalogListResponse =
  components["schemas"]["ActionCatalogListResponse"];
export type EligibilityRuleSchema =
  components["schemas"]["EligibilityRuleSchema"];
export type EligibilityOp = EligibilityRuleSchema["op"];
export type CampaignActionInput = components["schemas"]["CampaignActionInput"];
export type CampaignActionResponse =
  components["schemas"]["CampaignActionResponse"];
export type CampaignActionSummaryItem =
  components["schemas"]["CampaignActionSummaryItem"];
export type CampaignPreviewTotalsResponse =
  components["schemas"]["CampaignPreviewTotalsResponse"];
export type CampaignAssignmentResponse =
  components["schemas"]["CampaignAssignmentResponse"];
export type CampaignListItemResponse =
  components["schemas"]["CampaignListItemResponse"];
export type CampaignListResponse = components["schemas"]["CampaignListResponse"];
export type CampaignDetailResponse =
  components["schemas"]["CampaignDetailResponse"];
export type CampaignWriteRequest = components["schemas"]["CampaignWriteRequest"];
export type CampaignApproveRequest =
  components["schemas"]["CampaignApproveRequest"];
export type CampaignStatus = CampaignDetailResponse["status"];

export interface CampaignQueryParams {
  page?: number;
  page_size?: number;
  batch_id?: string;
  status?: CampaignStatus;
}

export type CustomerSortOption =
  | "probability_desc"
  | "probability_asc"
  | "monthly_charges_desc"
  | "tenure_asc"
  | "external_id_asc";

export type CustomerFilterTier = "high" | "medium" | "low";

export interface CustomerQueryParams {
  batch_id: string;
  tier?: CustomerFilterTier;
  contract?: string;
  search?: string;
  sort?: CustomerSortOption;
  page?: number;
  page_size?: number;
}

export type BatchStatus =
  | "validation_failed"
  | "queued"
  | "scoring"
  | "completed"
  | "failed";

export interface UploadValidationErrorDetails {
  batch_id?: string;
  row_count?: number;
  error_count?: number;
  errors?: ValidationErrorItemSchema[];
}

export interface UploadProgressEvent {
  loaded: number;
  total: number;
  percent: number;
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
}

export interface CalibrationCurvePayload {
  prob_pred: number[];
  prob_true: number[];
  bin_counts: number[];
  bin_lowers?: number[];
  bin_uppers?: number[];
}

export interface EvaluatedSplitMetrics {
  roc_auc?: number;
  pr_auc?: number;
  brier_score?: number;
  log_loss?: number;
  ece?: number;
  top_decile_lift?: number;
  recall_at_top_10_pct?: number;
  recall_at_top_20_pct?: number;
  calibration_curve?: CalibrationCurvePayload;
}

export interface CvSummaryStats {
  mean?: number;
  std?: number;
}

export interface CvFamilyEntry {
  summary?: Record<string, CvSummaryStats>;
  mean_inference_ms?: number;
}

export interface ParsedModelMetrics {
  selected_family?: string;
  calibration_selection?: {
    selected_method?: string;
    reason?: string;
  };
  selection?: {
    rationale?: string;
    pr_auc_delta?: number;
  };
  cv?: {
    dummy?: CvFamilyEntry;
    logistic_regression?: CvFamilyEntry;
    catboost?: CvFamilyEntry;
  };
  test_calibrated?: EvaluatedSplitMetrics;
  test_uncalibrated?: EvaluatedSplitMetrics;
}

export interface GlobalShapEntry {
  feature: string;
  mean_abs_shap: number;
  mean_shap: number;
}

export interface ReadyCheckResponse {
  status: "ready" | "not_ready";
  checks: {
    database?: {
      ok: boolean;
      current_version?: string | null;
      detail?: string | null;
    };
    model?: {
      ok: boolean;
      expected_version?: string | null;
      loaded_version?: string | null;
      model_family?: string | null;
    };
    redis?: {
      ok: boolean;
      detail?: string | null;
    };
  };
}
