import type { StoredJob } from "@/lib/api/useStoredJob";
import type { ResultKind } from "@/lib/api/types";
import { ErrorNotice, JobStatus } from "./messages";

/** Progress, cancellation and errors of a stored job. */
export function JobPanel<K extends ResultKind>({ task }: { task: StoredJob<K> }) {
  return (
    <>
      {task.error && <ErrorNotice error={task.error} />}
      {(task.submitting || (task.stored && !task.error)) && (
        <JobStatus job={task.submitting ? undefined : task.job} onCancel={task.cancel} />
      )}
    </>
  );
}
