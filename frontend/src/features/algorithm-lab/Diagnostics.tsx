/** Aids for choosing parameters. Neither declares an optimum. */
import { useState } from "react";
import { LineChart } from "@/components/charts/basic";
import { ErrorNotice, Loading, Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/fields";
import { Panel, Table } from "@/components/ui/layout";
import { useComputed } from "@/lib/api/jobs";
import { formatNumber } from "@/lib/format";

export function KSelection({ data, onUse }: { data: object; onUse: (k: number) => void }) {
  const [max, setMax] = useState(8);
  const [body, setBody] = useState<object | null>(null);
  const request = { ...data, k_min: 1, k_max: max };
  const selection = useComputed("/api/clustering/k-selection", body, "k_selection");
  const stale = body !== null && JSON.stringify(body) !== JSON.stringify(request);

  return (
    <Panel
      title="Choosing k: elbow and silhouette"
      actions={
        <div className="flex items-end gap-2">
          <div className="w-24">
            <Field label="Largest k">
              {(props) => <Input {...props} type="number" min={2} max={30} value={max} onChange={(e) => setMax(Math.min(30, Math.max(2, Math.floor(Number(e.target.value)) || 2)))} />}
            </Field>
          </div>
          <Button variant="secondary" onClick={() => setBody(request)} disabled={selection.isFetching}>
            Explore k
          </Button>
        </div>
      }
    >
      {body === null && <p className="text-muted">Fits K-Means for each k from 1 upward on the current pipeline.</p>}
      {selection.isFetching && <Loading label="Fitting each k…" />}
      {selection.isError && <ErrorNotice error={selection.error} />}
      {selection.data && (
        <div className={stale ? "space-y-3 opacity-50" : "space-y-3"}>
          {stale && <p role="status" className="text-warning">These curves are from earlier settings.</p>}
          <Warnings items={selection.data.warnings} />
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <LineChart
              label="Inertia against k"
              x={selection.data.points.map((p) => p.k)}
              y={selection.data.points.map((p) => p.inertia)}
              xTitle="k"
              yTitle="inertia"
              mark={selection.data.elbow_k === null ? undefined : { x: selection.data.elbow_k, text: "elbow (heuristic)" }}
            />
            <LineChart
              label="Silhouette against k"
              x={selection.data.points.map((p) => p.k)}
              y={selection.data.points.map((p) => p.silhouette.value)}
              xTitle="k"
              yTitle="silhouette"
            />
          </div>
          <p className="text-xs text-muted">
            {selection.data.elbow_k === null
              ? "No clear elbow in this curve."
              : `The curve bends most at k = ${selection.data.elbow_k}. This is a geometric heuristic, not an optimum.`}
          </p>
          <Table
            caption="Results for each k"
            head={["k", "Inertia", "Silhouette", <span key="use" className="sr-only">Action</span>]}
            rows={selection.data.points.map((p) => [
              p.k,
              formatNumber(p.inertia, 6),
              formatNumber(p.silhouette.value),
              <Button key={p.k} variant="secondary" size="sm" onClick={() => onUse(p.k)}>Use k = {p.k}</Button>,
            ])}
          />
        </div>
      )}
    </Panel>
  );
}

export function KDistance({ data, minSamples, metric, eps }: { data: object; minSamples: number; metric: string; eps: number }) {
  const [body, setBody] = useState<object | null>(null);
  const request = { ...data, min_samples: minSamples, metric };
  const curve = useComputed("/api/clustering/k-distance", body, "k_distance");
  const stale = body !== null && JSON.stringify(body) !== JSON.stringify(request);

  return (
    <Panel
      title="Choosing ε: k-distance graph"
      actions={<Button variant="secondary" size="sm" onClick={() => setBody(request)} disabled={curve.isFetching}>Draw curve</Button>}
    >
      {body === null && <p className="text-muted">Shows each point’s distance to its min_samples-th neighbour, counting itself.</p>}
      {curve.isFetching && <Loading label="Measuring neighbour distances…" />}
      {curve.isError && <ErrorNotice error={curve.error} />}
      {curve.data && (
        <div className={stale ? "opacity-50" : undefined}>
          {stale && <p role="status" className="text-warning">This curve is from earlier settings.</p>}
          <LineChart
            label="Sorted k-distance curve"
            x={curve.data.distances.map((_, i) => i + 1)}
            y={curve.data.distances}
            xTitle="points, sorted"
            yTitle={`distance to neighbour ${curve.data.k}`}
            mark={{ y: eps, text: `current ε = ${formatNumber(eps)}` }}
          />
          <p className="text-xs text-muted">
            A point is core exactly when its value is at or below ε. A sharp bend can suggest a value; none is automatically best.
          </p>
        </div>
      )}
    </Panel>
  );
}
