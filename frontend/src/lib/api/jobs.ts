/** Computations run as server jobs: submit, poll until finished, optionally cancel. */
import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError, apiRequest, type Envelope } from "./client";
import type { Job, JobAccepted, ResultKind, ResultOf } from "./types";

const FIRST_DELAY_MS = 150;
const MAX_DELAY_MS = 1500;

export const isActive = (job: Job | undefined) =>
  job === undefined || job.state === "queued" || job.state === "running";

export const pollDelay = (updates: number) =>
  Math.min(MAX_DELAY_MS, Math.round(FIRST_DELAY_MS * 1.3 ** updates));

export async function submitJob(path: string, body: object, signal?: AbortSignal): Promise<string> {
  const accepted = await apiRequest<Envelope<JobAccepted>>(path, { method: "POST", json: body, signal });
  return accepted.data.job_id;
}

const fetchJob = async (id: string, signal?: AbortSignal) =>
  (await apiRequest<Envelope<Job>>(`/api/jobs/${id}`, { signal })).data;

export const cancelJob = (id: string) =>
  apiRequest<Envelope<Job>>(`/api/jobs/${id}`, { method: "DELETE" });

export function useSubmitJob(path: string, onAccepted: (jobId: string) => void) {
  return useMutation({
    mutationFn: (body: object) => submitJob(path, body),
    onSuccess: onAccepted,
  });
}

export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: ["job", jobId],
    enabled: jobId !== null,
    queryFn: ({ signal }) => fetchJob(jobId!, signal),
    refetchInterval: (query) => {
      if (query.state.error) return false;
      return isActive(query.state.data) ? pollDelay(query.state.dataUpdateCount) : false;
    },
    staleTime: Infinity,
  });
}

/** The result of a finished job, only if it is of the expected kind. */
export function resultOf<K extends ResultKind>(job: Job | undefined, kind: K): ResultOf<K> | null {
  return job?.state === "succeeded" && job.result?.kind === kind ? (job.result as ResultOf<K>) : null;
}

const pause = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(signal.reason as Error);
    });
  });

async function runToCompletion<K extends ResultKind>(
  path: string,
  body: object,
  kind: K,
  signal: AbortSignal,
): Promise<ResultOf<K>> {
  const id = await submitJob(path, body);
  try {
    for (let attempt = 0; ; attempt += 1) {
      const job = await fetchJob(id, signal);
      const result = resultOf(job, kind);
      if (result) return result;
      if (!isActive(job)) {
        throw new ApiError(
          job.error?.message ?? `The job was ${job.state}.`,
          job.error?.code ?? "JOB_FAILED",
          null,
          null,
          job.error?.field ?? null,
        );
      }
      await pause(pollDelay(attempt), signal);
    }
  } catch (error) {
    // Nobody is waiting any more, so free the worker.
    if (signal.aborted) void cancelJob(id).catch(() => undefined);
    throw error;
  }
}

/** For supporting computations (plot coordinates) that follow automatically from a view. */
export function useComputed<K extends ResultKind>(path: string, body: object | null, kind: K) {
  return useQuery({
    queryKey: ["computed", path, body],
    enabled: body !== null,
    queryFn: ({ signal }) => runToCompletion(path, body!, kind, signal),
    staleTime: Infinity,
    // The session may briefly be at its job limit; that resolves itself.
    retry: (failures, error) => failures < 5 && error instanceof ApiError && error.code === "TOO_MANY_JOBS",
    retryDelay: 1000,
  });
}
