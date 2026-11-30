import type {
  ActionCatalogCreateRequest,
  ActionCatalogItemResponse,
  ActionCatalogListResponse,
  ApiErrorEnvelope,
  BatchErrorReportResponse,
  BatchItemResponse,
  BatchListResponse,
  BatchPreviewResponse,
  BatchSegmentsResponse,
  BatchSummaryResponse,
  BatchUploadResponse,
  CampaignApproveRequest,
  CampaignAssignmentPage,
  CampaignAssignmentQueryParams,
  CampaignComparisonResponse,
  CampaignDetailResponse,
  CampaignDuplicateRequest,
  CampaignListResponse,
  CampaignOutcomeInitializeRequest,
  CampaignOutcomeItemResponse,
  CampaignOutcomeListResponse,
  CampaignOutcomeQueryParams,
  CampaignOutcomeSummaryResponse,
  CampaignOutcomeUpdateRequest,
  CampaignQueryParams,
  CampaignReturnRequest,
  CampaignWriteRequest,
  CustomerExplanationResponse,
  CustomerListResponse,
  CustomerProfileResponse,
  CustomerQueryParams,
  FeedbackCreateRequest,
  FeedbackListResponse,
  LoginRequest,
  ModelInfoResponse,
  ReadyCheckResponse,
  UploadProgressEvent,
  UploadValidationErrorDetails,
  UserResponse,
  ValidationErrorItemSchema,
} from "./types";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_URL;
  if (raw && raw.trim().length > 0) {
    return raw.replace(/\/+$/, "");
  }
  return DEFAULT_API_BASE_URL;
}

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(
    status: number,
    code: string,
    message: string,
    details?: unknown
  ) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function readCsrfCookie(): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const cookies = document.cookie.split(";");
  for (const part of cookies) {
    const trimmed = part.trim();
    if (trimmed.startsWith("churnbrief_csrf=")) {
      return decodeURIComponent(trimmed.slice("churnbrief_csrf=".length));
    }
  }
  return null;
}

type UnauthorizedHandler = () => void;
let onUnauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null) {
  onUnauthorizedHandler = handler;
}

const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  skipAuthRedirect?: boolean;
  skipCsrf?: boolean;
  signal?: AbortSignal;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const method = options.method ?? "GET";
  const url = `${getApiBaseUrl()}${path}`;
  const headers = new Headers();
  headers.set("Accept", "application/json");

  let encodedBody: string | undefined;
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    encodedBody = JSON.stringify(options.body);
  }

  if (MUTATING_METHODS.has(method) && !options.skipCsrf) {
    const csrf = readCsrfCookie();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: encodedBody,
      credentials: "include",
      signal: options.signal,
    });
  } catch (err) {
    throw new ApiRequestError(
      0,
      "NETWORK_ERROR",
      err instanceof Error
        ? `Unable to reach the ChurnBrief API (${err.message}).`
        : "Unable to reach the ChurnBrief API."
    );
  }

  if (!response.ok) {
    let envelope: ApiErrorEnvelope | null = null;
    try {
      envelope = (await response.json()) as ApiErrorEnvelope;
    } catch {
      envelope = null;
    }

    const code =
      envelope?.error?.code ??
      (response.status === 401 ? "UNAUTHENTICATED" : "HTTP_ERROR");
    const message =
      envelope?.error?.message ??
      `Request failed with status ${response.status}.`;

    if (response.status === 401 && !options.skipAuthRedirect) {
      onUnauthorizedHandler?.();
    }

    throw new ApiRequestError(
      response.status,
      code,
      message,
      envelope?.error?.details
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function getReadiness(
  signal?: AbortSignal
): Promise<ReadyCheckResponse> {
  const url = `${getApiBaseUrl()}/ready`;
  const response = await fetch(url, {
    method: "GET",
    headers: { Accept: "application/json" },
    credentials: "include",
    signal,
  });
  const payload = (await response.json()) as ReadyCheckResponse;
  if (payload.status !== "ready" && payload.status !== "not_ready") {
    throw new ApiRequestError(response.status, "READINESS_UNAVAILABLE", "API readiness could not be checked.");
  }
  return payload;
}

export function submitFeedback(body: FeedbackCreateRequest): Promise<void> {
  return apiRequest<void>("/api/v1/feedback", {
    method: "POST",
    body,
    skipAuthRedirect: true,
    skipCsrf: true,
  });
}

export function fetchFeedback(page: number, signal?: AbortSignal): Promise<FeedbackListResponse> {
  return apiRequest<FeedbackListResponse>(`/api/v1/feedback?page=${page}`, { signal });
}

export async function loginWithPassword(
  credentials: LoginRequest
): Promise<UserResponse> {
  await apiRequest<void>("/api/v1/auth/login", {
    method: "POST",
    body: credentials,
    skipAuthRedirect: true,
    skipCsrf: true,
  });
  return fetchCurrentUser({ skipAuthRedirect: true });
}

export async function logoutSession(): Promise<void> {
  try {
    await apiRequest<void>("/api/v1/auth/logout", {
      method: "POST",
      skipAuthRedirect: true,
    });
  } catch (error) {
    if (!(error instanceof ApiRequestError && error.status === 401)) {
      throw error;
    }
  }
}

export async function fetchCurrentUser(opts?: {
  skipAuthRedirect?: boolean;
  signal?: AbortSignal;
}): Promise<UserResponse> {
  return apiRequest<UserResponse>("/api/v1/auth/me", {
    method: "GET",
    skipAuthRedirect: opts?.skipAuthRedirect,
    signal: opts?.signal,
  });
}

export async function fetchBatches(
  page = 1,
  pageSize = 50,
  signal?: AbortSignal,
  status?: "completed"
): Promise<BatchListResponse> {
  const search = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (status) search.set("status", status);
  return apiRequest<BatchListResponse>(`/api/v1/batches?${search.toString()}`, {
    signal,
  });
}

export async function fetchBatch(
  batchId: string,
  signal?: AbortSignal
): Promise<BatchItemResponse> {
  return apiRequest<BatchItemResponse>(`/api/v1/batches/${encodeURIComponent(batchId)}`, {
    signal,
  });
}

export async function fetchBatchSummary(
  batchId: string,
  signal?: AbortSignal
): Promise<BatchSummaryResponse> {
  return apiRequest<BatchSummaryResponse>(
    `/api/v1/batches/${batchId}/summary`,
    { signal }
  );
}

export async function fetchBatchSegments(
  batchId: string,
  signal?: AbortSignal
): Promise<BatchSegmentsResponse> {
  return apiRequest<BatchSegmentsResponse>(
    `/api/v1/batches/${encodeURIComponent(batchId)}/segments`,
    { signal }
  );
}

export async function previewBatchCsv(
  file: File,
  columnMapping?: Record<string, string>
): Promise<BatchPreviewResponse> {
  const url = `${getApiBaseUrl()}/api/v1/batches/preview`;
  const headers = new Headers();
  headers.set("Accept", "application/json");
  const csrf = readCsrfCookie();
  if (csrf) {
    headers.set("X-CSRF-Token", csrf);
  }
  const formData = new FormData();
  formData.append("file", file, file.name);
  if (columnMapping) {
    formData.append("column_mapping", JSON.stringify(columnMapping));
  }
  let response: Response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers,
      body: formData,
      credentials: "include",
    });
  } catch (err) {
    throw new ApiRequestError(
      0,
      "NETWORK_ERROR",
      err instanceof Error
        ? `Unable to reach the ChurnBrief API (${err.message}).`
        : "Unable to reach the ChurnBrief API."
    );
  }
  if (!response.ok) {
    let envelope: ApiErrorEnvelope | null = null;
    try {
      envelope = (await response.json()) as ApiErrorEnvelope;
    } catch {
      envelope = null;
    }
    if (response.status === 401) {
      onUnauthorizedHandler?.();
    }
    throw new ApiRequestError(
      response.status,
      envelope?.error?.code ?? "HTTP_ERROR",
      envelope?.error?.message ?? `Preview failed with status ${response.status}.`,
      envelope?.error?.details
    );
  }
  return (await response.json()) as BatchPreviewResponse;
}

export function getBatchTemplateUrl(): string {
  return `${getApiBaseUrl()}/api/v1/batches/template`;
}

export function getBatchErrorsCsvUrl(batchId: string): string {
  return `${getApiBaseUrl()}/api/v1/batches/${encodeURIComponent(batchId)}/errors?format=csv`;
}

export async function fetchBatchErrors(
  batchId: string,
  signal?: AbortSignal
): Promise<BatchErrorReportResponse> {
  return apiRequest<BatchErrorReportResponse>(
    `/api/v1/batches/${encodeURIComponent(batchId)}/errors?format=json`,
    { signal }
  );
}

export async function retryBatch(batchId: string): Promise<BatchUploadResponse> {
  return apiRequest<BatchUploadResponse>(
    `/api/v1/batches/${encodeURIComponent(batchId)}/retry`,
    { method: "POST" }
  );
}

export function extractValidationErrorDetails(
  details: unknown
): UploadValidationErrorDetails | null {
  if (!details || typeof details !== "object") {
    return null;
  }
  const raw = details as Record<string, unknown>;
  const batchId = typeof raw.batch_id === "string" ? raw.batch_id : undefined;
  const rowCount =
    typeof raw.row_count === "number" ? raw.row_count : undefined;
  const errorCount =
    typeof raw.error_count === "number" ? raw.error_count : undefined;

  let errors: ValidationErrorItemSchema[] | undefined;
  if (Array.isArray(raw.errors)) {
    errors = raw.errors
      .filter(
        (item): item is Record<string, unknown> =>
          Boolean(item) && typeof item === "object"
      )
      .map((item) => ({
        row: typeof item.row === "number" ? item.row : null,
        column: typeof item.column === "string" ? item.column : "file",
        message: typeof item.message === "string" ? item.message : "",
      }));
  }

  if (
    batchId === undefined &&
    rowCount === undefined &&
    errorCount === undefined &&
    errors === undefined
  ) {
    return null;
  }

  return {
    batch_id: batchId,
    row_count: rowCount,
    error_count: errorCount,
    errors,
  };
}

export function uploadBatchCsv(
  file: File,
  onProgress?: (event: UploadProgressEvent) => void,
  columnMapping?: Record<string, string>
): Promise<BatchUploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${getApiBaseUrl()}/api/v1/batches`, true);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");

    const csrf = readCsrfCookie();
    if (csrf) {
      xhr.setRequestHeader("X-CSRF-Token", csrf);
    }

    xhr.upload.onprogress = (event) => {
      if (!onProgress) {
        return;
      }
      const total = event.lengthComputable && event.total > 0 ? event.total : file.size;
      const percent =
        total > 0 ? Math.min(100, Math.round((event.loaded / total) * 100)) : 50;
      onProgress({ loaded: event.loaded, total, percent });
    };

    xhr.upload.onload = () => {
      onProgress?.({ loaded: file.size, total: file.size, percent: 100 });
    };

    xhr.onload = () => {
      let parsed: unknown = null;
      if (xhr.responseText) {
        try {
          parsed = JSON.parse(xhr.responseText) as unknown;
        } catch {
          parsed = null;
        }
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parsed as BatchUploadResponse);
        return;
      }

      const envelope = parsed as ApiErrorEnvelope | null;
      const code =
        envelope?.error?.code ??
        (xhr.status === 401 ? "UNAUTHENTICATED" : "HTTP_ERROR");
      const message =
        envelope?.error?.message ??
        `Upload failed with status ${xhr.status}.`;

      if (xhr.status === 401) {
        onUnauthorizedHandler?.();
      }

      reject(
        new ApiRequestError(xhr.status, code, message, envelope?.error?.details)
      );
    };

    xhr.onerror = () => {
      reject(
        new ApiRequestError(
          0,
          "NETWORK_ERROR",
          "Unable to reach the ChurnBrief API while uploading CSV."
        )
      );
    };

    xhr.onabort = () => {
      reject(
        new ApiRequestError(0, "UPLOAD_ABORTED", "CSV upload was cancelled.")
      );
    };

    const formData = new FormData();
    formData.append("file", file, file.name);
    if (columnMapping) {
      formData.append("column_mapping", JSON.stringify(columnMapping));
    }
    xhr.send(formData);
  });
}

export async function fetchCustomers(
  params: CustomerQueryParams,
  signal?: AbortSignal
): Promise<CustomerListResponse> {
  const search = new URLSearchParams({
    batch_id: params.batch_id,
    page: String(params.page ?? 1),
    page_size: String(params.page_size ?? 25),
    sort: params.sort ?? "probability_desc",
  });
  if (params.tier) {
    search.set("tier", params.tier);
  }
  if (params.contract) {
    search.set("contract", params.contract);
  }
  if (params.min_tenure !== undefined) {
    search.set("min_tenure", String(params.min_tenure));
  }
  if (params.max_tenure !== undefined) {
    search.set("max_tenure", String(params.max_tenure));
  }
  if (params.search && params.search.trim().length > 0) {
    search.set("search", params.search.trim());
  }
  return apiRequest<CustomerListResponse>(
    `/api/v1/customers?${search.toString()}`,
    { signal }
  );
}

export async function fetchCustomerProfile(
  customerId: string,
  signal?: AbortSignal
): Promise<CustomerProfileResponse> {
  return apiRequest<CustomerProfileResponse>(
    `/api/v1/customers/${customerId}`,
    { signal }
  );
}

export async function fetchCustomerExplanation(
  customerId: string,
  signal?: AbortSignal
): Promise<CustomerExplanationResponse> {
  return apiRequest<CustomerExplanationResponse>(
    `/api/v1/customers/${customerId}/explanation`,
    { signal }
  );
}

export async function fetchCurrentModel(
  signal?: AbortSignal
): Promise<ModelInfoResponse> {
  return apiRequest<ModelInfoResponse>("/api/v1/models/current", { signal });
}

export async function fetchActions(
  signal?: AbortSignal
): Promise<ActionCatalogListResponse> {
  return apiRequest<ActionCatalogListResponse>("/api/v1/actions", { signal });
}

export async function createCatalogAction(
  payload: ActionCatalogCreateRequest
): Promise<ActionCatalogItemResponse> {
  return apiRequest<ActionCatalogItemResponse>("/api/v1/actions", {
    method: "POST",
    body: payload,
  });
}

export async function fetchCampaigns(
  params?: CampaignQueryParams,
  signal?: AbortSignal
): Promise<CampaignListResponse> {
  const search = new URLSearchParams({
    page: String(params?.page ?? 1),
    page_size: String(params?.page_size ?? 25),
  });
  if (params?.batch_id) {
    search.set("batch_id", params.batch_id);
  }
  if (params?.status) {
    search.set("status", params.status);
  }
  return apiRequest<CampaignListResponse>(
    `/api/v1/campaigns?${search.toString()}`,
    { signal }
  );
}

export async function fetchCampaignDetail(
  campaignId: string,
  signal?: AbortSignal
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}?include_assignments=false`,
    { signal }
  );
}

export async function fetchCampaignAssignments(
  params: CampaignAssignmentQueryParams,
  signal?: AbortSignal
): Promise<CampaignAssignmentPage> {
  const query = new URLSearchParams({
    selection_run_id: params.selectionRunId,
    page: String(params.page),
  });
  if (params.search) query.set("search", params.search);
  if (params.actionId) query.set("action_id", params.actionId);
  return apiRequest<CampaignAssignmentPage>(
    `/api/v1/campaigns/${encodeURIComponent(params.campaignId)}/assignments?${query}`,
    { signal }
  );
}

export async function createCampaign(
  payload: CampaignWriteRequest
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>("/api/v1/campaigns", {
    method: "POST",
    body: payload,
  });
}

export async function updateCampaign(
  campaignId: string,
  payload: CampaignWriteRequest
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}`,
    {
      method: "PUT",
      body: payload,
    }
  );
}

export async function previewCampaign(
  campaignId: string
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}/preview?include_assignments=false`,
    { method: "POST" }
  );
}

export async function approveCampaign(
  campaignId: string,
  payload?: CampaignApproveRequest
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}/approve?include_assignments=false`,
    {
      method: "POST",
      body: payload,
    }
  );
}

export async function archiveCampaign(
  campaignId: string
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}/archive?include_assignments=false`,
    { method: "POST" }
  );
}

export async function duplicateCampaign(
  campaignId: string,
  payload?: CampaignDuplicateRequest
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}/duplicate?include_assignments=false`,
    {
      method: "POST",
      body: payload,
    }
  );
}

export async function fetchCampaignComparison(
  leftId: string,
  rightId: string,
  signal?: AbortSignal
): Promise<CampaignComparisonResponse> {
  const query = new URLSearchParams({
    left_id: leftId,
    right_id: rightId,
  });
  return apiRequest<CampaignComparisonResponse>(
    `/api/v1/campaigns/compare?${query.toString()}`,
    { signal }
  );
}

export async function returnCampaign(
  campaignId: string,
  payload: CampaignReturnRequest
): Promise<CampaignDetailResponse> {
  return apiRequest<CampaignDetailResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}/return?include_assignments=false`,
    {
      method: "POST",
      body: payload,
    }
  );
}

export function getCampaignExportCsvUrl(campaignId: string): string {
  return `${getApiBaseUrl()}/api/v1/campaigns/${encodeURIComponent(campaignId)}/export`;
}

export function getCampaignPdfReportUrl(campaignId: string): string {
  return `${getApiBaseUrl()}/api/v1/campaigns/${encodeURIComponent(campaignId)}/report.pdf`;
}

export async function initializeCampaignOutcomes(
  campaignId: string,
  payload: CampaignOutcomeInitializeRequest
): Promise<CampaignOutcomeSummaryResponse> {
  return apiRequest<CampaignOutcomeSummaryResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}/outcomes/initialize`,
    {
      method: "POST",
      body: payload,
    }
  );
}

export async function fetchCampaignOutcomes(
  params: CampaignOutcomeQueryParams,
  signal?: AbortSignal
): Promise<CampaignOutcomeListResponse> {
  const query = new URLSearchParams({
    page: String(params.page ?? 1),
    page_size: String(params.page_size ?? 25),
  });
  if (params.cohort) {
    query.set("cohort", params.cohort);
  }
  if (params.status) {
    query.set("status", params.status);
  }
  if (params.search && params.search.trim().length > 0) {
    query.set("search", params.search.trim());
  }
  return apiRequest<CampaignOutcomeListResponse>(
    `/api/v1/campaigns/${encodeURIComponent(params.campaignId)}/outcomes?${query.toString()}`,
    { signal }
  );
}

export async function updateCampaignOutcome(
  campaignId: string,
  outcomeId: string,
  payload: CampaignOutcomeUpdateRequest
): Promise<CampaignOutcomeItemResponse> {
  return apiRequest<CampaignOutcomeItemResponse>(
    `/api/v1/campaigns/${encodeURIComponent(campaignId)}/outcomes/${encodeURIComponent(outcomeId)}`,
    {
      method: "PATCH",
      body: payload,
    }
  );
}

export function getCampaignOutcomesExportUrl(campaignId: string): string {
  return `${getApiBaseUrl()}/api/v1/campaigns/${encodeURIComponent(campaignId)}/outcomes/export`;
}
