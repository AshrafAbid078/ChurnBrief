import type {
  ApiErrorEnvelope,
  BatchItemResponse,
  BatchListResponse,
  BatchSummaryResponse,
  CustomerExplanationResponse,
  CustomerListResponse,
  CustomerProfileResponse,
  CustomerQueryParams,
  LoginRequest,
  ModelInfoResponse,
  ReadyCheckResponse,
  UserResponse,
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
  signal?: AbortSignal
): Promise<BatchListResponse> {
  const search = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return apiRequest<BatchListResponse>(`/api/v1/batches?${search.toString()}`, {
    signal,
  });
}

export async function fetchBatch(
  batchId: string,
  signal?: AbortSignal
): Promise<BatchItemResponse> {
  return apiRequest<BatchItemResponse>(`/api/v1/batches/${batchId}`, {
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
