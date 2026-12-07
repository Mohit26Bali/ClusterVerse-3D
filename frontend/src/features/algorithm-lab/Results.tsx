import { Warnings } from "@/components/feedback/messages";
import { Panel, Stat, Table } from "@/components/ui/layout";
import type { ClusterRunResult, Metric } from "@/lib/api/types";
import { clusterStyle } from "@/lib/colors";
import { formatCount, formatDuration, formatNumber, metricText } from "@/lib/format";
import { ClusterPlot } from "./ClusterPlot";
import { Dendrogram } from "./Dendrogram";

export function MetricStat({ label, direction, metric }: { label: string; direction: string; metric: Metric }) {
  const { value, note } = metricText(metric);
  return <Stat label={`${label} · ${direction}`} value={value} note={note} />;
}

function Summary({ result }: { result: ClusterRunResult }) {
  const { run, context } = result;
  const { evaluation, summary, model } = run;
  return (
    <dl aria-label="Result summary" className="grid grid-cols-2 gap-3 lg:grid-cols-3">
      <Stat label="Clusters found" value={summary.n_clusters} note={`${formatCount(run.labels.length)} rows, ${context.features.length} features`} />
      {run.algorithm.name === "dbscan" && (
        <Stat label="Noise" value={`${summary.noise_percent.toFixed(1)}%`} note={`${formatCount(summary.noise_count)} points`} />
      )}
      <MetricStat label="Silhouette" direction="higher is better, −1 to 1" metric={evaluation.silhouette} />
      <MetricStat label="Davies-Bouldin" direction="lower is better" metric={evaluation.davies_bouldin} />
      <MetricStat label="Calinski-Harabasz" direction="higher is better" metric={evaluation.calinski_harabasz} />
      {evaluation.silhouette_native && (
        <MetricStat label={`Silhouette (${evaluation.silhouette_native.distance})`} direction="in the run's own distance" metric={evaluation.silhouette_native} />
      )}
      {model.type === "kmeans" && (
        <>
          <Stat label="Inertia (J)" value={formatNumber(model.inertia, 6)} note="Only comparable between K-Means runs on the same data." />
          <Stat label="Iterations" value={model.n_iter} note={model.reached_max_iter ? "Limit reached: convergence not confirmed." : "Stopped before the iteration limit."} />
        </>
      )}
      {model.type === "dbscan" && <Stat label="Core / border" value={`${formatCount(model.n_core)} / ${formatCount(model.n_border)}`} />}
      <Stat label="Fit time" value={formatDuration(run.fit_ms)} note="This machine; not a benchmark." />
    </dl>
  );
}

function Sizes({ result }: { result: ClusterRunResult }) {
  const { summary, labels } = result.run;
  const entries = Object.entries(summary.sizes).map(([id, size]) => [Number(id), size] as const);
  if (summary.noise_count > 0) entries.push([-1, summary.noise_count]);
  const largest = Math.max(1, ...entries.map(([, size]) => size));
  return (
    <Panel title="Cluster sizes">
      <Table
        caption="Cluster sizes"
        head={["Cluster", "Points", "Share", <span key="bar" className="sr-only">Relative size</span>]}
        rows={entries.map(([id, size]) => [
          clusterStyle(id).name,
          formatCount(size),
          `${((100 * size) / labels.length).toFixed(1)}%`,
          <span key={id} aria-hidden className="block h-2 w-40 rounded bg-elevated">
            <span className="block h-2 rounded" style={{ width: `${(100 * size) / largest}%`, background: clusterStyle(id).color }} />
          </span>,
        ])}
      />
    </Panel>
  );
}

function ModelDetails({ result }: { result: ClusterRunResult }) {
  const { model } = result.run;
  if (model.type === "kmeans") {
    const centroids = model.centroids_original ?? model.centroids;
    return (
      <Panel title={`Centroids (${model.centroids_original ? "original units" : "projected space"})`}>
        <Table
          caption="Centroid positions"
          head={["Cluster", ...(model.centroids_original ? result.context.features : centroids[0]!.map((_, i) => `Component ${i + 1}`))]}
          rows={centroids.map((c, i) => [clusterStyle(i).name, ...c.map((v) => formatNumber(v))])}
        />
        {result.context.preprocessing_report.cells_imputed > 0 && (
          <p className="mt-2 text-xs text-muted">These means include imputed values.</p>
        )}
      </Panel>
    );
  }
  if (model.type === "hierarchical") {
    return <Dendrogram model={model} rowIndices={result.context.row_indices} />;
  }
  return null;
}

export function Results({ result, data }: { result: ClusterRunResult; data: object | null }) {
  return (
    <div className="space-y-4">
      <Warnings items={[...result.context.warnings, ...result.run.warnings]} />
      <Summary result={result} />
      <p className="text-xs text-muted">
        Internal metrics describe geometry, favour compact round clusters, and do not show that groups are meaningful.
      </p>
      {data ? (
        <ClusterPlot result={result} data={data} />
      ) : (
        <p className="text-muted">A plot in the original features cannot be redrawn for this result.</p>
      )}
      <Sizes result={result} />
      <ModelDetails result={result} />
    </div>
  );
}
