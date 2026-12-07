import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, type Envelope } from "./client";
import { useSession } from "./session";
import type { ExperimentComparison, ExperimentDetail, ExperimentList, ExperimentSummary } from "./types";

export function useExperiments(offset: number, limit: number) {
  return useQuery({
    queryKey: ["experiments", offset, limit],
    enabled: useSession().isSuccess,
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<ExperimentList>>(`/api/experiments?offset=${offset}&limit=${limit}`, { signal }),
  });
}

export function useExperiment(id: string | null) {
  const ready = useSession().isSuccess;
  return useQuery({
    queryKey: ["experiment", id],
    enabled: id !== null && ready,
    queryFn: ({ signal }) => apiRequest<Envelope<ExperimentDetail>>(`/api/experiments/${id}`, { signal }),
  });
}

export function useSaveExperiment() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { job_id: string; name: string; reduction_job_id?: string | null }) =>
      apiRequest<Envelope<ExperimentSummary>>("/api/experiments", { method: "POST", json: body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["experiments"] }),
  });
}

export function useDeleteExperiment() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/experiments/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["experiments"] }),
  });
}

export function useExperimentComparison(ids: string[]) {
  return useQuery({
    queryKey: ["experiment-comparison", ids],
    enabled: ids.length >= 2,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<ExperimentComparison>>("/api/experiments/compare", {
        method: "POST",
        json: { experiment_ids: ids },
        signal,
      }),
  });
}
