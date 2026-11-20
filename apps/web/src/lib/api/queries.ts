import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  ApiRequestError,
  fetchBatch,
  fetchBatches,
  fetchBatchErrors,
  fetchBatchSummary,
  fetchCurrentModel,
  fetchCurrentUser,
  fetchCustomerExplanation,
  fetchCustomerProfile,
  fetchCustomers,
  getReadiness,
  loginWithPassword,
  logoutSession,
  retryBatch,
  uploadBatchCsv,
} from "./client";
import type {
  CustomerQueryParams,
  LoginRequest,
  UploadProgressEvent,
} from "./types";

export const BATCH_POLL_INTERVAL_MS = 2_500;

export function isBatchActive(status: string | null | undefined): boolean {
  return status === "queued" || status === "scoring";
}

export const queryKeys = {
  me: ["auth", "me"] as const,
  ready: ["health", "ready"] as const,
  batches: (page = 1, pageSize = 50) =>
    ["batches", { page, pageSize }] as const,
  batchDetail: (batchId: string) => ["batches", batchId] as const,
  batchSummary: (batchId: string) => ["batches", batchId, "summary"] as const,
  batchErrors: (batchId: string) => ["batches", batchId, "errors"] as const,
  customers: (params: CustomerQueryParams) => ["customers", params] as const,
  customerProfile: (customerId: string) =>
    ["customers", customerId, "profile"] as const,
  customerExplanation: (customerId: string) =>
    ["customers", customerId, "explanation"] as const,
  currentModel: ["models", "current"] as const,
};

function shouldRetryRequest(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiRequestError) {
    if (error.status >= 400 && error.status < 500) {
      return false;
    }
  }
  return failureCount < 1;
}

export function useCurrentUser(enabled = true) {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: ({ signal }) => fetchCurrentUser({ signal, skipAuthRedirect: true }),
    enabled,
    retry: shouldRetryRequest,
    staleTime: 60_000,
  });
}

export function useReadiness(enabled = true) {
  return useQuery({
    queryKey: queryKeys.ready,
    queryFn: ({ signal }) => getReadiness(signal),
    enabled,
    retry: false,
    staleTime: 30_000,
  });
}

export function useBatches(
  page = 1,
  pageSize = 50,
  enabled = true,
  options?: { pollActive?: boolean }
) {
  const pollActive = options?.pollActive ?? false;
  return useQuery({
    queryKey: queryKeys.batches(page, pageSize),
    queryFn: ({ signal }) => fetchBatches(page, pageSize, signal),
    enabled,
    retry: shouldRetryRequest,
    staleTime: pollActive ? 2_000 : 30_000,
    refetchInterval: pollActive
      ? (query) =>
          query.state.data?.items.some((item) => isBatchActive(item.status))
            ? BATCH_POLL_INTERVAL_MS
            : false
      : false,
  });
}

export function useBatch(
  batchId: string | null,
  options?: { pollActive?: boolean }
) {
  const pollActive = options?.pollActive ?? false;
  return useQuery({
    queryKey: queryKeys.batchDetail(batchId ?? "none"),
    queryFn: ({ signal }) => fetchBatch(batchId!, signal),
    enabled: Boolean(batchId),
    retry: shouldRetryRequest,
    staleTime: pollActive ? 2_000 : 15_000,
    refetchInterval: pollActive
      ? (query) =>
          isBatchActive(query.state.data?.status)
            ? BATCH_POLL_INTERVAL_MS
            : false
      : false,
  });
}

export function useBatchErrors(batchId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.batchErrors(batchId ?? "none"),
    queryFn: ({ signal }) => fetchBatchErrors(batchId!, signal),
    enabled: Boolean(batchId) && enabled,
    retry: shouldRetryRequest,
    staleTime: 60_000,
  });
}

export function useBatchSummary(batchId: string | null) {
  return useQuery({
    queryKey: queryKeys.batchSummary(batchId ?? "none"),
    queryFn: ({ signal }) => fetchBatchSummary(batchId!, signal),
    enabled: Boolean(batchId),
    retry: shouldRetryRequest,
    staleTime: 30_000,
  });
}

export function useCustomers(params: CustomerQueryParams | null) {
  return useQuery({
    queryKey: queryKeys.customers(
      params ?? { batch_id: "none", page: 1, page_size: 25 }
    ),
    queryFn: ({ signal }) => fetchCustomers(params!, signal),
    enabled: Boolean(params && params.batch_id),
    retry: shouldRetryRequest,
    staleTime: 15_000,
  });
}

export function useCustomerProfile(customerId: string | null) {
  return useQuery({
    queryKey: queryKeys.customerProfile(customerId ?? "none"),
    queryFn: ({ signal }) => fetchCustomerProfile(customerId!, signal),
    enabled: Boolean(customerId),
    retry: shouldRetryRequest,
    staleTime: 30_000,
  });
}

export function useCustomerExplanation(
  customerId: string | null,
  enabled = true
) {
  return useQuery({
    queryKey: queryKeys.customerExplanation(customerId ?? "none"),
    queryFn: ({ signal }) => fetchCustomerExplanation(customerId!, signal),
    enabled: Boolean(customerId) && enabled,
    retry: shouldRetryRequest,
    staleTime: 60_000,
  });
}

export function useCurrentModel(enabled = true) {
  return useQuery({
    queryKey: queryKeys.currentModel,
    queryFn: ({ signal }) => fetchCurrentModel(signal),
    enabled,
    retry: shouldRetryRequest,
    staleTime: 60_000,
  });
}

export function useLoginMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: LoginRequest) => loginWithPassword(payload),
    onSuccess: (user) => {
      client.setQueryData(queryKeys.me, user);
    },
  });
}

export function useLogoutMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => logoutSession(),
    onSuccess: () => {
      client.clear();
    },
  });
}

export function useUploadBatchMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      file: File;
      onProgress?: (event: UploadProgressEvent) => void;
    }) => uploadBatchCsv(payload.file, payload.onProgress),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["batches"] });
    },
    onError: (err) => {
      if (err instanceof ApiRequestError && err.status === 422) {
        void client.invalidateQueries({ queryKey: ["batches"] });
      }
    },
  });
}

export function useRetryBatchMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (batchId: string) => retryBatch(batchId),
    onSuccess: (_data, batchId) => {
      void client.invalidateQueries({ queryKey: ["batches"] });
      void client.invalidateQueries({ queryKey: queryKeys.batchDetail(batchId) });
    },
  });
}
