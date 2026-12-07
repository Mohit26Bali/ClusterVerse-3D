import { useState } from "react";
import { Chart } from "@/components/charts/Chart";
import { clusterTraces } from "@/components/charts/clusters";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { Field, Segmented, Select } from "@/components/ui/fields";
import { Panel, Table } from "@/components/ui/layout";
import { sameRows } from "@/features/visual-lab/reductions";
import { useComputed } from "@/lib/api/jobs";
import type { ComparisonResult, Evaluation, Metric } from "@/lib/api/types";
import { clusterStyle } from "@/lib/colors";
import { formatCount, formatDuration, formatNumber, metricText } from "@/lib/format";
import { insights, runNames } from "./insights";

function MetricCell({ metric }: { metric: Metric }) {
  const { value, note } = metricText(metric);
  return (
    <span className="block whitespace-normal">
      {value}
      {note && <span className="block max-w-56 font-sans text-muted">{note}</span>}
    </span>
  );
}

function Metrics({ result }: { result: ComparisonResult }) {
  const [view, setView] = useState<"native" | "common">("native");
  const names = runNames(result);
  const evaluations: Evaluation[] = view === "native" ? result.runs.map((r) => r.evaluation) : result.common_evaluations;
  const row = (label: string, read: (i: number) => React.ReactNode) => [label, ...result.runs.map((_, i) => read(i))];
  return (
    <Panel
      title="Metrics"
      actions={
        <Segmented
          label="Which rows are scored"
          value={view}
          onChange={setView}
          options={[{ value: "native", label: "Each run's own rows" }, { value: "common", label: "Common subset" }]}
        />
      }
    >
      <p className="mb-2 text-xs text-muted">
        {view === "native"
          ? "Each run is scored on the rows it did not mark as noise, so the rows may differ between columns."
          : `Every run is scored on the same ${formatCount(result.common_rows)} rows: those no run marked as noise. The algorithms themselves chose that subset.`}
      </p>
      <Table
        caption="Metric comparison"
        head={["Measure", ...names]}
        rows={[
          row("Clusters", (i) => result.runs[i]!.summary.n_clusters),
          row("Noise points", (i) => `${formatCount(result.runs[i]!.summary.noise_count)} (${result.runs[i]!.summary.noise_percent.toFixed(1)}%)`),
          row("Rows scored", (i) => `${evaluations[i]!.coverage_percent.toFixed(1)}%`),
          row("Silhouette (higher)", (i) => <MetricCell metric={evaluations[i]!.silhouette} />),
          row("Davies-Bouldin (lower)", (i) => <MetricCell metric={evaluations[i]!.davies_bouldin} />),
          row("Calinski-Harabasz (higher)", (i) => <MetricCell metric={evaluations[i]!.calinski_harabasz} />),
          row("Inertia (K-Means only)", (i) => {
            const model = result.runs[i]!.model;
            return model.type === "kmeans" ? formatNumber(model.inertia, 6) : "not defined";
          }),
          row("Fit time", (i) => formatDuration(result.runs[i]!.fit_ms)),
        ]}
      />
      <p className="mt-2 text-xs text-muted">
        There is no overall winner. These internal scores use Euclidean distance, favour compact round clusters and say
        nothing about whether the groups are meaningful.
      </p>
    </Panel>
  );
}

/** Three plots with one set of coordinates, one set of axis ranges and aligned colours. */
function Plots({ result, data }: { result: ComparisonResult; data: object }) {
  const features = result.context.features;
  const [view, setView] = useState<"pca" | "features">(features.length > 2 ? "pca" : "features");
  const [highlight, setHighlight] = useState<number | null>(null);
  const names = runNames(result);
  const points = useComputed(
    "/api/visualization/points",
    features.length >= 2
      ? { ...data, view: view === "pca" ? { type: "pca", n_components: 2 } : { type: "features", axes: features.slice(0, 2) } }
      : null,
    "points",
  );
  if (features.length < 2) return <p className="text-muted">Scatter plots need at least two features.</p>;
  if (points.isError) return <ErrorNotice error={points.error} />;
  if (!points.data) return <Loading label="Preparing coordinates…" />;
  if (!sameRows(points.data.context.row_indices, result.context.row_indices)) {
    return <ErrorNotice error={new Error("The data changed since this comparison. Run it again.")} />;
  }

  const { coordinates, axis_labels: axes, caveat } = points.data;
  const range = (axis: number): [number, number] => {
    const values = coordinates.map((c) => c[axis]!);
    const low = Math.min(...values);
    const high = Math.max(...values);
    const pad = (high - low) * 0.05 || 1;
    return [low - pad, high + pad];
  };
  const maps = result.colour_maps;
  const shades = [...new Set(maps.flatMap((m) => Object.values(m)))].filter((v) => v >= 0).sort((a, b) => a - b);

  return (
    <Panel title="Side by side">
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Segmented label="Comparison view" value={view} onChange={setView} options={[{ value: "features", label: "First two features" }, { value: "pca", label: "PCA projection" }]} />
        <div className="w-44">
          <Field label="Highlight colour group">
            {(props) => (
              <Select {...props} value={highlight ?? "all"} onChange={(e) => setHighlight(e.target.value === "all" ? null : Number(e.target.value))}>
                <option value="all">All</option>
                {shades.map((s) => <option key={s} value={s}>Group {s}</option>)}
                <option value={-1}>Noise</option>
              </Select>
            )}
          </Field>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 2xl:grid-cols-3">
        {result.runs.map((run, i) => {
          const map = maps[i]!;
          const own = highlight === null ? null : Number(Object.keys(map).find((k) => map[k] === highlight) ?? Number.NaN);
          const { traces } = clusterTraces({
            coordinates,
            labels: run.labels,
            rowIndices: result.context.row_indices,
            axisLabels: axes,
            centroids: null,
            highlight: own,
            colourOf: (label) => map[label] ?? label,
          });
          return (
            <figure key={i} className="m-0 min-w-0 rounded-card border border-border p-2">
              <figcaption className="px-1 font-medium">{names[i]}</figcaption>
              <Chart
                label={`${names[i]} clusters`}
                height={320}
                data={traces}
                layout={{
                  showlegend: false,
                  xaxis: { title: { text: axes[0] }, range: range(0) },
                  yaxis: { title: { text: axes[1] }, range: range(1) },
                }}
              />
            </figure>
          );
        })}
      </div>
      <p className="mt-2 text-xs text-muted">
        {caveat} Colours are matched to the first plot by overlap; a shared colour does not mean two clusters are the same thing.
        Numbers on the plots are each run’s own cluster ids.
      </p>
    </Panel>
  );
}

function Sizes({ result }: { result: ComparisonResult }) {
  const names = runNames(result);
  return (
    <Panel title="Cluster size distribution">
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {result.runs.map((run, i) => {
          const entries = Object.entries(run.summary.sizes).map(([id, size]) => [Number(id), size] as const);
          if (run.summary.noise_count) entries.push([-1, run.summary.noise_count]);
          return (
            <div key={i}>
              <h3 className="mb-1 font-medium">{names[i]}</h3>
              <Table
                caption={`${names[i]} cluster sizes`}
                head={["Cluster", "Points"]}
                rows={entries.map(([id, size]) => [clusterStyle(id).name, formatCount(size)])}
              />
            </div>
          );
        })}
      </div>
    </Panel>
  );
}

function Agreement({ result }: { result: ComparisonResult }) {
  const names = runNames(result);
  return (
    <Panel title="How much the groupings agree">
      <Table
        caption="Pairwise agreement"
        head={["Pair", "Adjusted Rand index", "Normalised mutual information", "Rows compared"]}
        rows={result.pairs.map((p) => [`${names[p.first]} and ${names[p.second]}`, formatNumber(p.agreement.ari), formatNumber(p.agreement.nmi), formatCount(p.agreement.n_used)])}
      />
      {result.external && (
        <div className="mt-3">
          <p className="mb-1 text-muted">
            Agreement with the held-out column “{result.reference_column}”. This measures resemblance to that column, not truth.
          </p>
          <Table
            caption="Agreement with the held-out column"
            head={["Run", "Adjusted Rand index", "Normalised mutual information", "Rows compared"]}
            rows={result.external.map((a, i) => [names[i], formatNumber(a.ari), formatNumber(a.nmi), formatCount(a.n_used)])}
          />
        </div>
      )}
    </Panel>
  );
}

export function ComparisonView({ result, data }: { result: ComparisonResult; data: object | null }) {
  const notes = insights(result);
  return (
    <div className="space-y-4">
      <Warnings items={[...result.context.warnings, ...result.warnings]} />
      {data ? <Plots result={result} data={data} /> : <p className="text-muted">The raw data is no longer available, so plots cannot be redrawn.</p>}
      <Metrics result={result} />
      <Panel title="Why they differ">
        {notes.length ? (
          <ul className="list-disc space-y-1 pl-5">
            {notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        ) : (
          <p className="text-muted">No pronounced differences stand out in cluster counts, noise, sizes or agreement.</p>
        )}
      </Panel>
      <Sizes result={result} />
      <Agreement result={result} />
      <Panel title="Run warnings">
        <div className="space-y-2">
          {result.runs.map((run, i) => (
            <div key={i}>
              <h3 className="font-medium">{runNames(result)[i]}</h3>
              {run.warnings.length ? <Warnings items={run.warnings} /> : <p className="text-muted">None.</p>}
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}
