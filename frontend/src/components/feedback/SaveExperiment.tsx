import { Save } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/fields";
import { useSaveExperiment } from "@/lib/api/experiments";
import { ErrorNotice } from "./messages";

interface Props {
  jobId: string;
  suggestedName: string;
  reductionJobId?: string | null;
}

export function SaveExperiment({ jobId, suggestedName, reductionJobId }: Props) {
  const [name, setName] = useState(suggestedName);
  const save = useSaveExperiment();
  const saved = save.isSuccess && save.variables.job_id === jobId;

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ job_id: jobId, name: name.trim(), reduction_job_id: reductionJobId ?? null });
  }

  return (
    <form onSubmit={submit} aria-label="Save experiment" className="space-y-2 rounded-card border border-border bg-surface p-3">
      <div className="flex flex-wrap items-end gap-2">
        <div className="min-w-48 flex-1">
          <Field label="Experiment name">
            {(props) => <Input {...props} maxLength={120} value={name} onChange={(e) => { setName(e.target.value); save.reset(); }} />}
          </Field>
        </div>
        <Button type="submit" variant="secondary" disabled={!name.trim() || save.isPending || saved}>
          <Save aria-hidden className="size-4" />
          {saved ? "Saved" : "Save"}
        </Button>
      </div>
      {save.error && <ErrorNotice error={save.error} />}
      {saved && (
        <p role="status" className="text-xs text-success">
          Saved. <Link className="underline" to="/history">Open Experiment History</Link>.
        </p>
      )}
      <p className="text-xs text-muted">Settings, labels, metrics and versions are stored; raw feature values are not.</p>
    </form>
  );
}
