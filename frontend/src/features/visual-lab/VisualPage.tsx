import { Atom, Download } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { SessionGate } from "@/app/SessionGate";
import { useActiveDataset } from "@/app/useActiveDataset";
import { EmptyState } from "@/components/feedback/EmptyState";
import { JobPanel } from "@/components/feedback/JobPanel";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { SaveExperiment } from "@/components/feedback/SaveExperiment";
import { Button } from "@/components/ui/button";
import { Field, Segmented, Select } from "@/components/ui/fields";
import { PageHeader, Panel } from "@/components/ui/layout";
import { ALGORITHMS } from "@/features/algorithm-lab/params";
import { NumberField, type DataFields } from "@/features/learn/shared";
import { resultOf, useComputed, useJob } from "@/lib/api/jobs";
import type { ReductionResult } from "@/lib/api/types";
import { useStoredJob } from "@/lib/api/useStoredJob";
import { clusterStyle } from "@/lib/colors";
import { dataRequest } from "@/lib/pipeline";
import { useWorkspace } from "@/stores/workspace";
import { PCADetails, SelectedRow, TSNEDetails } from "./details";
import { ProjectionPlot, type Colouring } from "./ProjectionPlot";
import { ReducedClustering } from "./ReducedClustering";
import { coordinatesCsv, DEFAULT_SETTINGS, METHODS, reductionSpec, sameRows, type Method, type Settings } from "./reductions";

function SettingsForm({ method, settings, update }: { method: Method; settings: Settings; update: (p: Partial<Settings>) => void }) {
  const metric = (
    <Field label="Distance">
      {(props) => (
        <Select {...props} value={settings.metric} onChange={(e) => update({ metric: e.target.value })}>
          <option value="euclidean">Euclidean</option>
          <option value="manhattan">Manhattan</option>
          <option value="cosine">Cosine</option>
        </Select>
      )}
    </Field>
  );
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {method === "tsne" && (
        <>
          <NumberField label="Perplexity" value={settings.perplexity} onChange={(v) => update({ perplexity: v })} min={1} step="any" hint="Must be below the row count." />
          <Field label="Learning rate">
            {(props) => (
              <Select {...props} value={settings.learningRate} onChange={(e) => update({ learningRate: e.target.value })}>
                {["auto", "10", "50", "200", "500", "1000"].map((v) => <option key={v}>{v}</option>)}
              </Select>
            )}
          </Field>
          <NumberField label="Iterations" value={settings.maxIter} onChange={(v) => update({ maxIter: v })} min={500} max={5000} hint="At least 500." />
          <Field label="Initialisation">
            {(props) => (
              <Select {...props} value={settings.init} onChange={(e) => update({ init: e.target.value })}>
                <option value="pca">PCA</option>
                <option value="random">Random</option>
              </Select>
            )}
          </Field>
          {metric}
        </>
      )}
      {method === "umap" && (
        <>
          <NumberField label="Neighbours" value={settings.neighbors} onChange={(v) => update({ neighbors: v })} min={2} hint="Small: local detail. Large: broader shape." />
          <NumberField label="Minimum distance" value={settings.minDist} onChange={(v) => update({ minDist: v })} min={0} max={1} step="any" />
          {metric}
        </>
      )}
      {method !== "pca" && <NumberField label="Random seed" value={settings.seed} onChange={(v) => update({ seed: v })} min={0} />}
    </div>
  );
}

/** Finished clustering runs of this dataset that cover exactly the rows being shown. */
function useColourSources(datasetId: string, rows: number[]) {
  const jobs = useWorkspace((s) => s.jobs);
  const kmeans = useJob(jobs[`run:${datasetId}:kmeans`]?.jobId ?? null).data;
  const dbscan = useJob(jobs[`run:${datasetId}:dbscan`]?.jobId ?? null).data;
  const hierarchical = useJob(jobs[`run:${datasetId}:hierarchical`]?.jobId ?? null).data;
  return [kmeans, dbscan, hierarchical].flatMap((job, i) => {
    const result = resultOf(job, "cluster_run");
    return result && sameRows(result.context.row_indices, rows) ? [{ id: ALGORITHMS[i]!.value, name: ALGORITHMS[i]!.label, jobId: job!.id, result }] : [];
  });
}

function Projection({ result, reductionJobId, data }: { result: ReductionResult; reductionJobId: string; data: DataFields }) {
  const { context } = result;
  const features = context.features;
  const sources = useColourSources(data.dataset_id, context.row_indices);
  const [colour, setColour] = useState("none");
  const [highlight, setHighlight] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const source = sources.find((s) => `run:${s.id}` === colour);
  const feature = colour.startsWith("feature:") ? colour.slice(8) : null;
  const dimensions = result.coordinates[0]!.length;
  const base = { ...(JSON.parse(JSON.stringify(data)) as object) };

  const values = useComputed("/api/visualization/points", feature ? { ...base, view: { type: "features", axes: [feature, feature] } } : null, "points");
  const model = source?.result.run.model;
  const centroids = result.method === "pca" && model?.type === "kmeans" ? model.centroids : null;
  const placed = useComputed("/api/visualization/points", centroids ? { ...base, view: { type: "pca", n_components: dimensions }, overlay: centroids } : null, "points");

  let colouring: Colouring = { type: "none" };
  if (source) colouring = { type: "clusters", labels: source.result.run.labels, centroids: placed.data?.overlay ?? null, highlight };
  else if (feature && values.data && sameRows(values.data.context.row_indices, context.row_indices)) {
    colouring = { type: "feature", name: feature, values: values.data.coordinates.map((c) => c[0]!) };
  }
  const axes = Array.from({ length: dimensions }, (_, i) =>
    result.method === "pca" ? `PC${i + 1} (${(100 * result.pca!.explained_variance_ratio[i]!).toFixed(1)}%)` : `${result.method === "tsne" ? "t-SNE" : "UMAP"} ${i + 1}`,
  );
  const download = () => {
    const url = URL.createObjectURL(new Blob([coordinatesCsv(context.row_indices, result.coordinates, result.method)], { type: "text/csv" }));
    const link = Object.assign(document.createElement("a"), { href: url, download: `${result.method}-coordinates.csv` });
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div role="note" className="rounded-card border border-cyan/40 bg-cyan/10 p-3">
        <p className="font-mono text-xs text-cyan">
          {METHODS[result.method].label} · {Object.entries(result.params).map(([k, v]) => `${k}=${String(v)}`).join(" · ")}
        </p>
        <p className="mt-1">{result.caveat}</p>
      </div>
      <Warnings items={[...context.warnings, ...result.warnings]} />
      <Panel
        title="Projection"
        actions={
          <Button variant="secondary" size="sm" onClick={download}>
            <Download aria-hidden className="size-3.5" />
            Coordinates CSV
          </Button>
        }
      >
        <div className="mb-3 flex flex-wrap gap-3">
          <div className="w-56">
            <Field label="Colour by">
              {(props) => (
                <Select {...props} value={colour} onChange={(e) => { setColour(e.target.value); setHighlight(null); }}>
                  <option value="none">Nothing</option>
                  {sources.map((s) => <option key={s.id} value={`run:${s.id}`}>{s.name} clusters</option>)}
                  {features.map((f) => <option key={f} value={`feature:${f}`}>{f} (preprocessed)</option>)}
                </Select>
              )}
            </Field>
          </div>
          {source && (
            <div className="w-44">
              <Field label="Highlight">
                {(props) => (
                  <Select {...props} value={highlight ?? "all"} onChange={(e) => setHighlight(e.target.value === "all" ? null : Number(e.target.value))}>
                    <option value="all">All clusters</option>
                    {Object.keys(source.result.run.summary.sizes).map((id) => <option key={id} value={id}>{clusterStyle(Number(id)).name}</option>)}
                    {source.result.run.summary.noise_count > 0 && <option value={-1}>Noise</option>}
                  </Select>
                )}
              </Field>
            </div>
          )}
        </div>
        {values.isError && <ErrorNotice error={values.error} />}
        {feature && values.isFetching && <Loading label="Fetching feature values…" />}
        <ProjectionPlot
          label="Projection scatter plot"
          coordinates={result.coordinates}
          rowIndices={context.row_indices}
          axisLabels={axes}
          colouring={colouring}
          equal
          onSelect={setSelected}
        />
        <p className="mt-1 text-xs text-muted">
          {sources.length === 0 && "Run an algorithm in the Algorithm Lab on this pipeline to colour by its clusters. "}
          {source && "Clusters were found in the original preprocessed features, not in this picture. "}
          {source && result.method !== "pca" && "Centroids are not drawn: they have no meaningful position here. "}
          Click a point to see its uploaded values. Use the camera button on the chart to download an image.
        </p>
        {selected !== null && (
          <div className="mt-3">
            <SelectedRow datasetId={data.dataset_id} row={context.row_indices[selected]!} />
          </div>
        )}
      </Panel>
      {source && (
        <SaveExperiment
          key={`${source.jobId}:${reductionJobId}`}
          jobId={source.jobId}
          reductionJobId={reductionJobId}
          suggestedName={`${source.name} with ${METHODS[result.method].label}`}
        />
      )}
      {result.pca && <PCADetails result={result} />}
      {result.tsne && <TSNEDetails result={result} />}
    </div>
  );
}

function Workspace({ data }: { data: DataFields }) {
  const [search, setSearch] = useSearchParams();
  const method = (Object.keys(METHODS) as Method[]).find((m) => m === search.get("method")) ?? "pca";
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const task = useStoredJob(`reduce:${data.dataset_id}:${method}`, "/api/visualization/reduce", "reduction");
  const spec = reductionSpec(method, settings);
  const body = spec ? { ...data, reduction: spec } : null;
  const submitted = task.stored ? (JSON.parse(task.stored.body) as DataFields & { reduction: object }) : null;

  return (
    <div className="space-y-4">
      <Segmented
        label="Projection method"
        value={method}
        onChange={(m) => setSearch({ method: m }, { replace: true })}
        options={(Object.keys(METHODS) as Method[]).map((m) => ({ value: m, label: METHODS[m].label }))}
      />
      <Panel title={METHODS[method].label}>
        <p className="mb-3 text-muted">{METHODS[method].about}</p>
        <div className="mb-3">
          <Segmented label="Dimensions" value={settings.dimensions} onChange={(d) => setSettings({ ...settings, dimensions: d })} options={[{ value: 2, label: "2D" }, { value: 3, label: "3D" }]} />
        </div>
        <SettingsForm method={method} settings={settings} update={(patch) => setSettings({ ...settings, ...patch })} />
        <Button className="mt-3" disabled={!body || task.running} onClick={() => body && task.run(body)}>
          Compute projection
        </Button>
        {task.result && task.isStale(body) && <p role="status" className="mt-2 text-warning">The projection below is from earlier settings.</p>}
      </Panel>
      <JobPanel task={task} />
      {task.result && submitted && (
        <>
          <Projection
            key={task.stored!.jobId}
            result={task.result}
            reductionJobId={task.stored!.jobId}
            data={{ dataset_id: submitted.dataset_id, preprocessing: submitted.preprocessing, sampling: submitted.sampling }}
          />
          <ReducedClustering key={`reduced-${task.stored!.jobId}`} request={submitted} reduction={task.result} />
        </>
      )}
    </div>
  );
}

function Lab() {
  const { datasetId, dataset, pipeline, query } = useActiveDataset();
  if (!datasetId) {
    return (
      <EmptyState icon={Atom} title="Load a dataset first">
        <Link className="text-cyan underline" to="/data">Upload a file or choose a sample</Link>.
      </EmptyState>
    );
  }
  if (query.isError) return <ErrorNotice error={query.error} />;
  if (!dataset || !pipeline) return <Loading label="Loading dataset…" />;
  const data = dataRequest(datasetId, pipeline);
  if (!data) {
    return (
      <EmptyState icon={Atom} title="Choose how to prepare the data">
        <Link className="text-cyan underline" to="/data?tab=preprocessing">Choose features and scaling</Link>.
      </EmptyState>
    );
  }
  return <Workspace key={datasetId} data={data} />;
}

export function VisualPage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Visual Lab">See high-dimensional data in 2D and 3D, and what each projection loses.</PageHeader>
      <SessionGate>
        <Lab />
      </SessionGate>
    </div>
  );
}
