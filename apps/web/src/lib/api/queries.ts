import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  ApiRequestError,
  approveCampaign,
  archiveCampaign,
  createCampaign,
  createCatalogAction,
  duplicateCampaign,
  fetchActions,
  fetchBatch,
  fetchBatches,
  fetchBatchErrors,
  fetchBatchSegments,
  fetchBatchSummary,
  fetchCampaignAssignments,
  fetchCampaignComparison,
  fetchCampaignDetail,
  fetchCampaignOutcomes,
  fetchCampaigns,
  fetchCurrentModel,
  fetchCurrentUser,
  fetchCustomerExplanation,
  fetchCustomerProfile,
  fetchCustomers,
  fetchFeedback,
  getReadiness,
  initializeCampaignOutcomes,
  loginWithPassword,
  logoutSession,
  previewBatchCsv,
  previewCampaign,
  retryBatch,
  returnCampaign,
  updateCampaign,
  updateCampaignOutcome,
  uploadBatchCsv,
} from "./client";
import type {
  ActionCatalogCreateRequest,
  CampaignApproveRequest,
  CampaignAssignmentQueryParams,
  CampaignDuplicateRequest,
  CampaignOutcomeInitializeRequest,
  CampaignOutcomeQueryParams,
  CampaignOutcomeUpdateRequest,
  CampaignQueryParams,
  CampaignReturnRequest,
  CampaignWriteRequest,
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
  batches: (page = 1, pageSize = 50, status?: "completed") =>
    ["batches", { page, pageSize, status }] as const,
  batchDetail: (batchId: string) => ["batches", batchId] as const,
  batchSummary: (batchId: string) => ["batches", batchId, "summary"] as const,
  batchSegments: (batchId: string) => ["batches", batchId, "segments"] as const,
  batchErrors: (batchId: string) => ["batches", batchId, "errors"] as const,
  customers: (params: CustomerQueryParams) => ["customers", params] as const,
  customerProfile: (customerId: string) =>
    ["customers", customerId, "profile"] as const,
  customerExplanation: (customerId: string) =>
    ["customers", customerId, "explanation"] as const,
  currentModel: ["models", "current"] as const,
  actions: ["actions"] as const,
  campaigns: (params?: CampaignQueryParams) =>
    ["campaigns", params ?? {}] as const,
  campaignDetail: (campaignId: string) =>
    ["campaigns", "detail", campaignId] as const,
  campaignAssignments: (params: CampaignAssignmentQueryParams) =>
    ["campaigns", "assignments", params] as const,
  campaignCompare: (leftId: string, rightId: string) =>
    ["campaigns", "compare", leftId, rightId] as const,
  campaignOutcomes: (params: CampaignOutcomeQueryParams) =>
    ["campaigns", "outcomes", params] as const,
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

export function useFeedbackInbox(managerId: string | undefined, page: number) {
  return useQuery({
    queryKey: ["feedback", managerId, page],
    queryFn: ({ signal }) => fetchFeedback(page, signal),
    enabled: Boolean(managerId),
    gcTime: 0,
    retry: shouldRetryRequest,
  });
}

export function useBatches(
  page = 1,
  pageSize = 50,
  enabled = true,
  options?: { pollActive?: boolean; status?: "completed" }
) {
  const pollActive = options?.pollActive ?? false;
  return useQuery({
    queryKey: queryKeys.batches(page, pageSize, options?.status),
    queryFn: ({ signal }) => fetchBatches(page, pageSize, signal, options?.status),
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

export function useBatchSelection(requestedBatchId: string | null, enabled: boolean) {
  const recent = useBatches(1, 50, enabled);
  const requested = useBatch(enabled ? requestedBatchId : null, { pollActive: true });
  const recentBatches = recent.data?.items ?? [];
  const recentCompleted = recentBatches.find((batch) => batch.status === "completed");
  const needsCompleted = enabled && requestedBatchId === null
    && recent.isSuccess && recentBatches.length > 0 && !recentCompleted;
  const completed = useBatches(1, 1, needsCompleted, { status: "completed" });
  const selected = requestedBatchId !== null
    ? requested.data
    : recentCompleted ?? completed.data?.items[0] ?? recentBatches[0];
  const options = selected && !recentBatches.some((batch) => batch.id === selected.id)
    ? [selected, ...recentBatches] : recentBatches;
  const activeQuery = requestedBatchId !== null ? requested : needsCompleted ? completed : recent;

  return {
    selected,
    options,
    isLoading: activeQuery.isLoading,
    isError: activeQuery.isError,
    error: activeQuery.error,
    refetch: activeQuery.refetch,
  };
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

export function useBatchSegments(batchId: string | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.batchSegments(batchId ?? "none"),
    queryFn: ({ signal }) => fetchBatchSegments(batchId!, signal),
    enabled: Boolean(batchId) && enabled,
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
      columnMapping?: Record<string, string>;
    }) => uploadBatchCsv(payload.file, payload.onProgress, payload.columnMapping),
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

export function usePreviewBatchMutation() {
  return useMutation({
    mutationFn: (payload: {
      file: File;
      columnMapping?: Record<string, string>;
    }) => previewBatchCsv(payload.file, payload.columnMapping),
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

export function useActions(enabled = true) {
  return useQuery({
    queryKey: queryKeys.actions,
    queryFn: ({ signal }) => fetchActions(signal),
    enabled,
    retry: shouldRetryRequest,
    staleTime: 60_000,
  });
}

export function useCreateActionMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: ActionCatalogCreateRequest) =>
      createCatalogAction(payload),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: queryKeys.actions });
    },
  });
}

export function useCampaigns(
  params?: CampaignQueryParams,
  enabled = true
) {
  return useQuery({
    queryKey: queryKeys.campaigns(params),
    queryFn: ({ signal }) => fetchCampaigns(params, signal),
    enabled,
    retry: shouldRetryRequest,
    staleTime: 15_000,
  });
}

export function useCampaignDetail(
  campaignId: string | null,
  enabled = true
) {
  return useQuery({
    queryKey: queryKeys.campaignDetail(campaignId ?? "none"),
    queryFn: ({ signal }) => fetchCampaignDetail(campaignId!, signal),
    enabled: Boolean(campaignId) && enabled,
    retry: shouldRetryRequest,
    staleTime: 15_000,
    refetchInterval: (query) => query.state.data?.preview_job_id ? 2_000 : false,
  });
}

export function useCampaignAssignments(params: CampaignAssignmentQueryParams, enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.campaignAssignments(params),
    queryFn: ({ signal }) => fetchCampaignAssignments(params, signal),
    enabled,
    retry: shouldRetryRequest,
    staleTime: 15_000,
  });
}

export function useCampaignComparison(
  leftId: string | null,
  rightId: string | null,
  enabled = true
) {
  const validPair = Boolean(leftId && rightId && leftId !== rightId);
  return useQuery({
    queryKey: queryKeys.campaignCompare(leftId ?? "none", rightId ?? "none"),
    queryFn: ({ signal }) => fetchCampaignComparison(leftId!, rightId!, signal),
    enabled: enabled && validPair,
    retry: shouldRetryRequest,
    staleTime: 10_000,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (data?.left.preview_job_id || data?.right.preview_job_id) {
        return 2_000;
      }
      return false;
    },
  });
}

export function useDuplicateCampaignMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      campaignId: string;
      body?: CampaignDuplicateRequest;
    }) => duplicateCampaign(payload.campaignId, payload.body),
    onSuccess: (detail) => {
      void client.invalidateQueries({ queryKey: ["campaigns"] });
      client.setQueryData(queryKeys.campaignDetail(detail.id), detail);
    },
  });
}

export function useCreateCampaignMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: CampaignWriteRequest) => createCampaign(payload),
    onSuccess: (detail) => {
      void client.invalidateQueries({ queryKey: ["campaigns"] });
      client.setQueryData(queryKeys.campaignDetail(detail.id), detail);
    },
  });
}

export function useUpdateCampaignMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: { campaignId: string; data: CampaignWriteRequest }) =>
      updateCampaign(payload.campaignId, payload.data),
    onSuccess: (detail) => {
      void client.invalidateQueries({ queryKey: ["campaigns"] });
      client.setQueryData(queryKeys.campaignDetail(detail.id), detail);
    },
  });
}

export function usePreviewCampaignMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (campaignId: string) => previewCampaign(campaignId),
    onSuccess: (detail) => {
      void client.invalidateQueries({ queryKey: ["campaigns"] });
      client.setQueryData(queryKeys.campaignDetail(detail.id), detail);
    },
  });
}

export function useApproveCampaignMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      campaignId: string;
      body?: CampaignApproveRequest;
    }) => approveCampaign(payload.campaignId, payload.body),
    onSuccess: (detail) => {
      void client.invalidateQueries({ queryKey: ["campaigns"] });
      client.setQueryData(queryKeys.campaignDetail(detail.id), detail);
    },
  });
}

export function useArchiveCampaignMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (campaignId: string) => archiveCampaign(campaignId),
    onSuccess: (detail) => {
      void client.invalidateQueries({ queryKey: ["campaigns"] });
      client.setQueryData(queryKeys.campaignDetail(detail.id), detail);
    },
  });
}

export function useReturnCampaignMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      campaignId: string;
      body: CampaignReturnRequest;
    }) => returnCampaign(payload.campaignId, payload.body),
    onSuccess: (detail) => {
      void client.invalidateQueries({ queryKey: ["campaigns"] });
      client.setQueryData(queryKeys.campaignDetail(detail.id), detail);
    },
  });
}

export function useCampaignOutcomes(
  params: CampaignOutcomeQueryParams,
  enabled = true
) {
  return useQuery({
    queryKey: queryKeys.campaignOutcomes(params),
    queryFn: ({ signal }) => fetchCampaignOutcomes(params, signal),
    enabled: Boolean(params.campaignId) && enabled,
    retry: shouldRetryRequest,
    staleTime: 10_000,
  });
}

export function useInitializeOutcomesMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      campaignId: string;
      body: CampaignOutcomeInitializeRequest;
    }) => initializeCampaignOutcomes(payload.campaignId, payload.body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["campaigns", "outcomes"] });
      void client.invalidateQueries({ queryKey: ["campaigns", "detail"] });
    },
  });
}

export function useUpdateOutcomeMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      campaignId: string;
      outcomeId: string;
      body: CampaignOutcomeUpdateRequest;
    }) =>
      updateCampaignOutcome(payload.campaignId, payload.outcomeId, payload.body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["campaigns", "outcomes"] });
    },
  });
}
