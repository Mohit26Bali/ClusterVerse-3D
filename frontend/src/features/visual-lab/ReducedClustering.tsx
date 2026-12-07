/** Clustering the projected coordinates: a different problem, offered only with consent. */
import { useCallback, useState } from "react";
import { JobPanel } from "@/components/feedback/JobPanel";
import { Warnings } from "@/components/feedback/messages";
import { Checkbox, Segmented } from "@/components/ui/fields";
import { Panel, Stat } from "@/components/ui/layout";
import { ParamForm } from "@/features/algorithm-lab/ParamForm";
import { ALGORITHMS, DEFAULTS, type Algorithm, type AnyParams } from "@/features/algorithm-lab/params";
import { MetricStat } from "@/features/algorithm-lab/Results";
import type { ReductionResult } from "@/lib/api/types";
import { useStoredJob } from "@/lib/api/useStoredJob";
import { ProjectionPlot } from "./ProjectionPlot";
import { sameRows } from "./reductions";

interface Request {
  dataset_id: string;
  reduction: object;
}

export function ReducedClustering({ request, reduction }: { request: Request; reduction: ReductionResult }) {
  const [accepted, setAccepted] = useState(false);
  const [algorithm, setAlgorithm] = useState<Algorithm>("kmeans");
  const task = useStoredJob(`reduced:${request.dataset_id}:${reduction.method}`, "/api/clustering/run", "cluster_run");
  const ignore = useCallback(() => undefined, []);
  const { reduction: spec, ...data } = request;
  const run = (params: AnyParams) =>
    task.run({ ...data, algorithm: { name: algorithm, params }, space: { type: "reduced", reduction: spec, acknowledged_warning: true } });
  const result = task.result;
  const matching =
    result !== null &&
    JSON.stringify((JSON.parse(task.stored!.body) as { space: { reduction: object } }).space.reduction) === JSON.stringify(spec) &&
    sameRows(result.context.row_indices, reduction.context.row_indices);

  return (
    <details className="rounded-card border border-border bg-surface p-3">
      <summary className="cursor-pointer font-semibold">Advanced: cluster the projected coordinates</summary>
      <div className="mt-3 space-y-3">
        <p className="rounded-control border border-warning/40 bg-warning/10 p-3">
          This changes the mathematical problem. Distances in a projection are not distances in your data,
          and scores computed here describe the picture, not the original features.
        </p>
        <Checkbox label="I understand and want to cluster the projection" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
        {accepted && (
          <>
            <Segmented label="Algorithm for the projection" value={algorithm} options={ALGORITHMS} onChange={setAlgorithm} />
            <div className="max-w-sm">
              <ParamForm key={algorithm} algorithm={algorithm} initial={DEFAULTS[algorithm]} disabled={task.running} onChange={ignore} onRun={run} />
            </div>
            <JobPanel task={task} />
            {result && matching && (
              <Panel title="Clusters of the projection">
                <Warnings items={[...result.context.warnings, ...result.run.warnings]} />
                <dl className="my-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
                  <Stat label="Clusters found" value={result.run.summary.n_clusters} />
                  <MetricStat label="Silhouette" direction="in projected space" metric={result.run.evaluation.silhouette} />
                  <MetricStat label="Davies-Bouldin" direction="in projected space" metric={result.run.evaluation.davies_bouldin} />
                  <MetricStat label="Calinski-Harabasz" direction="in projected space" metric={result.run.evaluation.calinski_harabasz} />
                </dl>
                <ProjectionPlot
                  label="Clustering of the projection"
                  coordinates={reduction.coordinates}
                  rowIndices={reduction.context.row_indices}
                  axisLabels={reduction.coordinates[0]!.map((_, i) => `dimension ${i + 1}`)}
                  colouring={{ type: "clusters", labels: result.run.labels, centroids: null, highlight: null }}
                  equal
                />
              </Panel>
            )}
          </>
        )}
      </div>
    </details>
  );
}
