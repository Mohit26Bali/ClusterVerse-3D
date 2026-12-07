import { CircleAlert, LoaderCircle, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ApiError, type ApiWarning } from "@/lib/api/client";
import { isActive } from "@/lib/api/jobs";
import type { Job } from "@/lib/api/types";
import { formatDuration } from "@/lib/format";

export function ErrorNotice({ error, children }: { error: Error; children?: ReactNode }) {
  return (
    <div role="alert" className="flex gap-3 rounded-card border border-error/50 bg-error/10 p-3">
      <CircleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-error" />
      <div className="space-y-1">
        <p>{error.message}</p>
        {error instanceof ApiError && error.requestId && (
          <p className="font-mono text-xs text-muted">Request {error.requestId}</p>
        )}
        {children}
      </div>
    </div>
  );
}

export function Warnings({ items }: { items: ApiWarning[] }) {
  if (items.length === 0) return null;
  return (
    <ul aria-label="Warnings" className="space-y-1.5">
      {items.map((warning, i) => (
        <li key={`${warning.code}-${i}`} className="flex gap-2 rounded-control border border-warning/40 bg-warning/10 px-3 py-2 text-xs">
          <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0 text-warning" />
          <span>
            <span className="sr-only">Warning: </span>
            {warning.message}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 text-muted">
      <LoaderCircle aria-hidden className="size-4 animate-spin" />
      {label}
    </p>
  );
}

/** Real job state and stage; there is no invented percentage. */
export function JobStatus({ job, onCancel }: { job: Job | undefined; onCancel: () => void }) {
  if (job && !isActive(job)) {
    if (job.state === "succeeded") return null;
    const message = job.error?.message ?? `The job was ${job.state.replace("_", " ")}.`;
    return job.state === "cancelled" ? (
      <p role="status" className="text-muted">The run was cancelled.</p>
    ) : (
      <ErrorNotice error={new Error(message)} />
    );
  }
  const elapsed = job?.elapsed_ms;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-3">
      <Loading label={`${job?.stage ?? "submitting"}${elapsed ? ` · ${formatDuration(elapsed)}` : ""}`} />
      {job && (
        <Button variant="secondary" size="sm" onClick={onCancel}>
          Cancel
        </Button>
      )}
    </div>
  );
}
