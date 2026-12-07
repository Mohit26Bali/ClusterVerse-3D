/** A job tied to a place in the interface, so its result survives moving between pages. */
import { useEffect } from "react";
import { useWorkspace } from "@/stores/workspace";
import { ApiError } from "./client";
import { cancelJob, isActive, resultOf, useJob, useSubmitJob } from "./jobs";
import type { ResultKind } from "./types";

export function useStoredJob<K extends ResultKind>(slot: string, path: string, kind: K) {
  const stored = useWorkspace((s) => s.jobs[slot]);
  const setJob = useWorkspace((s) => s.setJob);
  const clearJob = useWorkspace((s) => s.clearJob);
  const submit = useSubmitJob(path, () => undefined);
  const job = useJob(stored?.jobId ?? null);

  const expired = job.error instanceof ApiError && job.error.status === 404;
  useEffect(() => {
    if (expired) clearJob(slot);
  }, [expired, clearJob, slot]);

  return {
    stored,
    job: job.data,
    result: resultOf(job.data, kind),
    error: submit.error ?? (expired ? null : job.error),
    submitting: submit.isPending,
    running: submit.isPending || (stored !== undefined && !job.error && isActive(job.data)),
    run: (body: object) =>
      submit.mutate(body, { onSuccess: (jobId) => setJob(slot, { jobId, body: JSON.stringify(body) }) }),
    cancel: () => {
      if (stored) void cancelJob(stored.jobId).then(() => job.refetch());
    },
    isStale: (body: object | null) => stored !== undefined && (body === null || JSON.stringify(body) !== stored.body),
  };
}

export type StoredJob<K extends ResultKind> = ReturnType<typeof useStoredJob<K>>;
