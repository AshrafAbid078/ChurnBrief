import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  ApiRequestError,
  fetchBatches,
  fetchBatchSummary,
  fetchCurrentModel,
  fetchCurrentUser,
  fetchCustomerExplanation,
  fetchCustomerProfile,
  fetchCustomers,
  getReadiness,
  loginWithPassword,
  logoutSession,
} from "./client";
import type { CustomerQueryParams, LoginRequest } from "./types";

export const queryKeys = {
  me: ["auth", "me"] as const,
  ready: ["health", "ready"] as const,
  batches: (page = 1, pageSize = 50) =>
    ["batches", { page, pageSize }] as const,
  batchSummary: (batchId: string) => ["batches", batchId, "summary"] as const,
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
    queryFn: ({ signal }) => fetchCurrentUser({ signal }),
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

export function useBatches(page = 1, pageSize = 50, enabled = true) {
  return useQuery({
    queryKey: queryKeys.batches(page, pageSize),
    queryFn: ({ signal }) => fetchBatches(page, pageSize, signal),
    enabled,
    retry: shouldRetryRequest,
    staleTime: 30_000,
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
    placeholderData: (prev) => prev,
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
    onSettled: () => {
      client.clear();
    },
  });
}
