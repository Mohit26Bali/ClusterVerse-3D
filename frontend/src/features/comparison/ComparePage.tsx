import { GitCompareArrows } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router";
import { SessionGate } from "@/app/SessionGate";
import { useActiveDataset } from "@/app/useActiveDataset";
import { EmptyState } from "@/components/feedback/EmptyState";
import { JobPanel } from "@/components/feedback/JobPanel";
import { ErrorNotice, Loading } from "@/components/feedback/messages";
import { SaveExperiment } from "@/components/feedback/SaveExperiment";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Select } from "@/components/ui/fields";
import { PageHeader, Panel } from "@/components/ui/layout";
import { ParamForm } from "@/features/algorithm-lab/ParamForm";
import { ALGORITHMS, DEFAULTS, type Algorithm, type AnyParams } from "@/features/algorithm-lab/params";
import { dataOf, type DataFields } from "@/features/learn/shared";
import type { DatasetDetail } from "@/lib/api/types";
import { useStoredJob } from "@/lib/api/useStoredJob";
import { dataRequest } from "@/lib/pipeline";
import { useWorkspace } from "@/stores/workspace";
import { ComparisonView } from "./ComparisonView";

interface Stored {
  algorithms: { name: Algorithm; params: AnyParams }[];
  reference_column: string | null;
}

function Studio({ data, dataset }: { data: DataFields; dataset: DatasetDetail }) {
  const slot = `compare:${data.dataset_id}`;
  const task = useStoredJob(slot, "/api/clustering/compare", "comparison");
  const jobs = useWorkspace((s) => s.jobs);

  // Start from the last comparison, else from each algorithm's last run, else the defaults.
  const [initial] = useState(() => {
    const previous = task.stored ? (JSON.parse(task.stored.body) as Stored) : null;
    const params = Object.fromEntries(
      ALGORITHMS.map(({ value }) => {
        const own = jobs[`run:${data.dataset_id}:${value}`];
        const fromRun = own ? (JSON.parse(own.body) as { algorithm: { params: AnyParams } }).algorithm.params : undefined;
        return [value, previous?.algorithms.find((a) => a.name === value)?.params ?? fromRun ?? DEFAULTS[value]];
      }),
    ) as Record<Algorithm, AnyParams>;
    return {
      params,
      included: previous ? previous.algorithms.map((a) => a.name) : ALGORITHMS.map((a) => a.value),
      reference: previous?.reference_column ?? "",
    };
  });
  const [params, setParams] = useState<Record<Algorithm, AnyParams | null>>(initial.params);
  const [included, setIncluded] = useState<Algorithm[]>(initial.included);
  const [reference, setReference] = useState(initial.reference);

  const setKmeans = useCallback((p: AnyParams | null) => setParams((s) => ({ ...s, kmeans: p })), []);
  const setDbscan = useCallback((p: AnyParams | null) => setParams((s) => ({ ...s, dbscan: p })), []);
  const setHierarchical = useCallback((p: AnyParams | null) => setParams((s) => ({ ...s, hierarchical: p })), []);
  const setters = { kmeans: setKmeans, dbscan: setDbscan, hierarchical: setHierarchical };

  const chosen = ALGORITHMS.map((a) => a.value).filter((a) => included.includes(a));
  const ready = chosen.length >= 2 && chosen.every((a) => params[a] !== null);
  const heldOut = dataset.columns.filter((c) => !data.preprocessing.features.includes(c.name));
  const body = ready
    ? {
        ...data,
        algorithms: chosen.map((name) => ({ name, params: params[name] })),
        reference_column: heldOut.some((c) => c.name === reference) ? reference : null,
      }
    : null;
  const submitted = task.stored ? dataOf(task.stored.body) : null;

  return (
    <div className="space-y-4">
      <Panel title="One shared experiment">
        <p className="mb-3 text-muted">All algorithms receive the same rows, features and preprocessing, shown in the bar above.</p>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
          {ALGORITHMS.map(({ value, label }) => (
            <fieldset key={value} className="min-w-0 rounded-card border border-border p-3">
              <legend className="px-1">
                <Checkbox
                  label={label}
                  checked={included.includes(value)}
                  onChange={(e) => setIncluded((s) => (e.target.checked ? [...s, value] : s.filter((a) => a !== value)))}
                />
              </legend>
              <div className={included.includes(value) ? undefined : "opacity-40"}>
                <ParamForm algorithm={value} initial={initial.params[value]} disabled={!included.includes(value)} onChange={setters[value]} />
              </div>
            </fieldset>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <div className="w-72">
            <Field label="Held-out label column (optional)" hint="Not used for clustering; only to report agreement.">
              {(props) => (
                <Select {...props} value={reference} onChange={(e) => setReference(e.target.value)}>
                  <option value="">None</option>
                  {heldOut.map((c) => <option key={c.name}>{c.name}</option>)}
                </Select>
              )}
            </Field>
          </div>
          <Button disabled={!body || task.running} onClick={() => body && task.run(body)}>
            <GitCompareArrows aria-hidden className="size-4" />
            Compare algorithms
          </Button>
          {chosen.length < 2 && <p className="text-warning">Include at least two algorithms.</p>}
        </div>
        {task.result && task.isStale(body) && <p role="status" className="mt-2 text-warning">The comparison below is from earlier settings.</p>}
      </Panel>
      <JobPanel task={task} />
      {task.result && submitted && (
        <>
          <SaveExperiment key={`save-${task.stored!.jobId}`} jobId={task.stored!.jobId} suggestedName="Algorithm comparison" />
          <ComparisonView key={task.stored!.jobId} result={task.result} data={submitted} />
        </>
      )}
    </div>
  );
}

function Gate() {
  const { datasetId, dataset, pipeline, query } = useActiveDataset();
  if (!datasetId) {
    return (
      <EmptyState icon={GitCompareArrows} title="Load a dataset first">
        <Link className="text-cyan underline" to="/data">Upload a file or choose a sample</Link>.
      </EmptyState>
    );
  }
  if (query.isError) return <ErrorNotice error={query.error} />;
  if (!dataset || !pipeline) return <Loading label="Loading dataset…" />;
  const data = dataRequest(datasetId, pipeline);
  if (!data) {
    return (
      <EmptyState icon={GitCompareArrows} title="Choose how to prepare the data">
        <Link className="text-cyan underline" to="/data?tab=preprocessing">Choose features and scaling</Link>.
      </EmptyState>
    );
  }
  return <Studio key={datasetId} data={data} dataset={dataset} />;
}

export function ComparePage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Comparison Studio">The same data, three sets of assumptions.</PageHeader>
      <SessionGate>
        <Gate />
      </SessionGate>
    </div>
  );
}
