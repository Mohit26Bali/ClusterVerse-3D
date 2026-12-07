/** Runs the same algorithm with another scaling and reports how much the grouping changes. */
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { JobPanel } from "@/components/feedback/JobPanel";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/fields";
import { Panel, Table } from "@/components/ui/layout";
import { apiRequest, type Envelope } from "@/lib/api/client";
import { resultOf, useJob } from "@/lib/api/jobs";
import type { RunAgreement } from "@/lib/api/types";
import { useStoredJob } from "@/lib/api/useStoredJob";
import { formatNumber, metricText } from "@/lib/format";
import { SCALERS, type Scaler } from "@/lib/pipeline";

interface ClusterBody {
  preprocessing: { scaler: Scaler };
}

export function ScalerCheck({ jobId, body }: { jobId: string; body: string }) {
  const original = JSON.parse(body) as ClusterBody;
  const used = original.preprocessing.scaler;
  const choices = (Object.keys(SCALERS) as Scaler[]).filter((s) => s !== used);
  const [scaler, setScaler] = useState<Scaler>(used === "none" ? "standard" : "none");
  const task = useStoredJob(`scaler:${jobId}`, "/api/clustering/run", "cluster_run");
  const first = resultOf(useJob(jobId).data, "cluster_run");
  const second = task.result;
  const agreement = useQuery({
    queryKey: ["agreement", jobId, task.stored?.jobId],
    enabled: second !== null,
    staleTime: Infinity,
    queryFn: ({ signal }) =>
      apiRequest<Envelope<RunAgreement>>("/api/jobs/agreement", {
        method: "POST",
        json: { first: jobId, second: task.stored!.jobId },
        signal,
      }),
  });
  const compared = task.stored ? (JSON.parse(task.stored.body) as ClusterBody).preprocessing.scaler : scaler;

  return (
    <Panel title="Does scaling change the answer?">
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-48">
          <Field label="Compare with scaling">
            {(props) => (
              <Select {...props} value={scaler} onChange={(e) => setScaler(e.target.value as Scaler)}>
                {choices.map((s) => (
                  <option key={s} value={s}>{SCALERS[s].label}</option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        <Button
          variant="secondary"
          disabled={task.running}
          onClick={() => task.run({ ...original, preprocessing: { ...original.preprocessing, scaler } })}
        >
          Run comparison
        </Button>
      </div>
      <p className="mt-2 text-xs text-muted">
        Same algorithm and parameters. A distance threshold such as ε means something different after rescaling.
      </p>
      <div className="mt-3 space-y-3">
        <JobPanel task={task} />
        {agreement.isError && <ErrorNotice error={agreement.error} />}
        {second && !agreement.data && !agreement.isError && <Loading />}
        {first && second && agreement.data && (
          <>
            <p>
              Agreement between the two groupings (adjusted Rand index):{" "}
              <strong>{formatNumber(agreement.data.data.agreement.ari)}</strong>{" "}
              <span className="text-muted">
                over {agreement.data.data.agreement.n_used} rows. 1 means identical groups; about 0 means no better than chance.
              </span>
            </p>
            <Warnings items={second.context.warnings} />
            <Table
              caption="Results under each scaling"
              head={["Measure", SCALERS[used].label, SCALERS[compared].label]}
              rows={[
                ["Clusters", first.run.summary.n_clusters, second.run.summary.n_clusters],
                ["Noise points", first.run.summary.noise_count, second.run.summary.noise_count],
                ["Silhouette (own space)", metricText(first.run.evaluation.silhouette).value, metricText(second.run.evaluation.silhouette).value],
              ]}
            />
            <p className="text-xs text-muted">Each score is measured in its own scaled space, so the two silhouettes are not a ranking.</p>
          </>
        )}
      </div>
    </Panel>
  );
}
