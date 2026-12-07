import { FlaskConical, SlidersHorizontal } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { SessionGate } from "@/app/SessionGate";
import { SaveExperiment } from "@/components/feedback/SaveExperiment";
import { LearnPanel } from "@/features/learn/LearnPanel";
import { useActiveDataset } from "@/app/useActiveDataset";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorNotice, JobStatus, Loading } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/fields";
import { PageHeader, Panel } from "@/components/ui/layout";
import { ApiError } from "@/lib/api/client";
import { cancelJob, isActive, resultOf, useJob, useSubmitJob } from "@/lib/api/jobs";
import { dataRequest } from "@/lib/pipeline";
import { useWorkspace } from "@/stores/workspace";
import { KDistance, KSelection } from "./Diagnostics";
import { ParamForm } from "./ParamForm";
import {
  ABOUT,
  ALGORITHMS,
  DEFAULTS,
  type Algorithm,
  type AnyParams,
  type DBSCANParams,
  type KMeansParams,
} from "./params";
import { Results } from "./Results";
import { ScalerCheck } from "./ScalerCheck";

type DataFields = NonNullable<ReturnType<typeof dataRequest>>;

function storedParams(body: string | undefined): AnyParams | undefined {
  return body ? (JSON.parse(body) as { algorithm: { params: AnyParams } }).algorithm.params : undefined;
}

function Workbench({ data, algorithm }: { data: DataFields; algorithm: Algorithm }) {
  const slot = `run:${data.dataset_id}:${algorithm}`;
  const stored = useWorkspace((s) => s.jobs[slot]);
  const setJob = useWorkspace((s) => s.setJob);
  const clearJob = useWorkspace((s) => s.clearJob);

  const [form, setForm] = useState(() => ({ version: 0, initial: storedParams(stored?.body) ?? DEFAULTS[algorithm] }));
  const [params, setParams] = useState<AnyParams | null>(form.initial);

  const submit = useSubmitJob("/api/clustering/run", () => undefined);
  const job = useJob(stored?.jobId ?? null);
  const expired = job.error instanceof ApiError && job.error.status === 404;
  useEffect(() => {
    if (expired) clearJob(slot);
  }, [expired, clearJob, slot]);

  const body = (p: AnyParams) => ({ ...data, algorithm: { name: algorithm, params: p } });
  const run = (p: AnyParams) => {
    const request = body(p);
    submit.mutate(request, { onSuccess: (jobId) => setJob(slot, { jobId, body: JSON.stringify(request) }) });
  };
  const onChange = useCallback((p: AnyParams | null) => setParams(p), []);

  const running = submit.isPending || (stored !== undefined && !job.error && isActive(job.data));
  const result = resultOf(job.data, "cluster_run");
  const stale = result !== null && (params === null || JSON.stringify(body(params)) !== stored?.body);
  const submitted = stored ? (JSON.parse(stored.body) as DataFields) : null;
  const resultData = submitted && {
    dataset_id: submitted.dataset_id,
    preprocessing: submitted.preprocessing,
    sampling: submitted.sampling,
  };

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_19rem]">
      <aside aria-label="Parameters" className="space-y-4 lg:order-2">
        <Panel title="Parameters">
          <ParamForm
            key={form.version}
            algorithm={algorithm}
            initial={form.initial}
            disabled={running}
            onChange={onChange}
            onRun={run}
          />
        </Panel>
        <Panel title="How it works">
          <p className="font-mono text-xs text-cyan">{ABOUT[algorithm].formula}</p>
          <p className="mt-2 text-xs text-muted">{ABOUT[algorithm].text}</p>
        </Panel>
      </aside>

      <div className="min-w-0 space-y-4 lg:order-1">
        {algorithm === "kmeans" && params && (
          <KSelection
            data={data}
            onUse={(k) => {
              const next = { ...(params as KMeansParams), k };
              setForm((f) => ({ version: f.version + 1, initial: next }));
              setParams(next);
            }}
          />
        )}
        {algorithm === "dbscan" && params && (
          <KDistance
            data={data}
            minSamples={(params as DBSCANParams).min_samples}
            metric={(params as DBSCANParams).metric}
            eps={(params as DBSCANParams).eps}
          />
        )}

        {submit.error && <ErrorNotice error={submit.error} />}
        {job.error && !expired && <ErrorNotice error={job.error} />}
        {(submit.isPending || (stored && !job.error)) && (
          <JobStatus
            job={submit.isPending ? undefined : job.data}
            onCancel={() => void cancelJob(stored!.jobId).then(() => job.refetch())}
          />
        )}

        {!stored && !submit.isPending && (
          <EmptyState icon={FlaskConical} title="No result yet">
            Set the parameters, then run clustering on the current pipeline.
          </EmptyState>
        )}

        {result && resultData && (
          <div className="space-y-3">
            {stale && (
              <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-warning/50 bg-warning/10 p-3">
                <span>These results are from earlier settings.</span>
                <Button size="sm" disabled={!params || running} onClick={() => params && run(params)}>
                  Run with current settings
                </Button>
              </div>
            )}
            <div className={stale ? "opacity-60" : undefined}>
              <Results key={stored!.jobId} result={result} data={resultData} />
            </div>
            <SaveExperiment key={`save-${stored!.jobId}`} jobId={stored!.jobId} suggestedName={`${ALGORITHMS.find((a) => a.value === algorithm)!.label} run`} />
            <ScalerCheck key={`scaler-${stored!.jobId}`} jobId={stored!.jobId} body={stored!.body} />
          </div>
        )}
      </div>
    </div>
  );
}

function Lab() {
  const { datasetId, dataset, pipeline, query } = useActiveDataset();
  const [search, setSearch] = useSearchParams();
  const algorithm = ALGORITHMS.find((a) => a.value === search.get("algorithm"))?.value ?? "kmeans";

  if (!datasetId) {
    return (
      <EmptyState icon={FlaskConical} title="Load a dataset first">
        <Link className="text-cyan underline" to="/data">Upload a file or choose a sample</Link>.
      </EmptyState>
    );
  }
  if (query.isError) return <ErrorNotice error={query.error} />;
  if (!dataset || !pipeline) return <Loading label="Loading dataset…" />;

  const data = dataRequest(datasetId, pipeline);
  if (!data) {
    return (
      <EmptyState icon={SlidersHorizontal} title="Choose how to prepare the data">
        {pipeline.features.length === 0 ? "No features are selected. " : "No scaling method has been chosen, and none is applied silently. "}
        <Link className="text-cyan underline" to="/data?tab=preprocessing">Open preprocessing</Link>.
      </EmptyState>
    );
  }
  const mode: "run" | "learn" = search.get("mode") === "learn" ? "learn" : "run";
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <Segmented label="Algorithm" value={algorithm} options={ALGORITHMS} onChange={(value) => setSearch({ algorithm: value, mode }, { replace: true })} />
        <Segmented
          label="Mode"
          value={mode}
          options={[{ value: "run", label: "Run" }, { value: "learn", label: "Learn step by step" }]}
          onChange={(value) => setSearch({ algorithm, mode: value }, { replace: true })}
        />
      </div>
      {mode === "learn" ? (
        <LearnPanel data={data} rows={dataset.n_rows} algorithm={algorithm} />
      ) : (
        <Workbench key={`${datasetId}:${algorithm}`} data={data} algorithm={algorithm} />
      )}
    </div>
  );
}

export function AlgorithmPage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Algorithm Lab">Run one algorithm on your prepared data and study what it did.</PageHeader>
      <SessionGate>
        <Lab />
      </SessionGate>
    </div>
  );
}
