import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, type Envelope } from "./client";
import { useSession } from "./session";
import type {
  DatasetDetail,
  DatasetPreview,
  DatasetStatistics,
  DatasetSummary,
  PreprocessingPreview,
  Sample,
} from "./types";

export interface CsvOptions {
  encoding?: string;
  delimiter?: "," | ";" | "\t" | "|";
  decimal?: "." | ",";
  rename_duplicates?: boolean;
  sheet?: string;
}

function useReady() {
  return useSession().isSuccess;
}

export function useDatasets() {
  return useQuery({
    queryKey: ["datasets"],
    enabled: useReady(),
    queryFn: ({ signal }) =>
      apiRequest<Envelope<{ items: DatasetSummary[] }>>("/api/datasets", { signal }),
  });
}

export function useSamples() {
  return useQuery({
    queryKey: ["samples"],
    enabled: useReady(),
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<{ items: Sample[] }>>("/api/datasets/samples", { signal }),
  });
}

export function useDataset(id: string | null) {
  const ready = useReady();
  return useQuery({
    queryKey: ["dataset", id],
    enabled: ready && id !== null,
    queryFn: ({ signal }) => apiRequest<Envelope<DatasetDetail>>(`/api/datasets/${id}`, { signal }),
  });
}

export function usePreview(id: string, offset: number, limit: number) {
  return useQuery({
    queryKey: ["preview", id, offset, limit],
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<DatasetPreview>>(
        `/api/datasets/${id}/preview?offset=${offset}&limit=${limit}`,
        { signal },
      ),
  });
}

export function useStatistics(id: string, method: "pearson" | "spearman") {
  return useQuery({
    queryKey: ["statistics", id, method],
    placeholderData: keepPreviousData,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<DatasetStatistics>>(`/api/datasets/${id}/statistics?method=${method}`, {
        signal,
      }),
  });
}

export function usePreprocessingPreview(body: object | null) {
  return useQuery({
    queryKey: ["preprocessing", body],
    enabled: body !== null,
    placeholderData: keepPreviousData,
    retry: false,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<PreprocessingPreview>>("/api/preprocessing/preview", {
        method: "POST",
        json: body,
        signal,
      }),
  });
}

function useRefreshDatasets() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ["datasets"] });
}

export function useUpload() {
  const refresh = useRefreshDatasets();
  return useMutation({
    mutationFn: ({ file, options }: { file: File; options: CsvOptions }) => {
      const form = new FormData();
      form.append("file", file);
      form.append("options", JSON.stringify(options));
      return apiRequest<Envelope<DatasetDetail>>("/api/datasets/upload", { method: "POST", form });
    },
    onSuccess: refresh,
  });
}

export function useCreateSample() {
  const refresh = useRefreshDatasets();
  return useMutation({
    mutationFn: (name: string) =>
      apiRequest<Envelope<DatasetDetail>>(`/api/datasets/samples/${name}`, { method: "POST" }),
    onSuccess: refresh,
  });
}

export function useDeleteDataset() {
  const refresh = useRefreshDatasets();
  return useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/datasets/${id}`, { method: "DELETE" }),
    onSuccess: refresh,
  });
}
