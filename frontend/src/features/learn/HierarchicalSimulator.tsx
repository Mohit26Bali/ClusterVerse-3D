import type { Data } from "plotly.js";
import { useState } from "react";
import { Chart } from "@/components/charts/Chart";
import { JobPanel } from "@/components/feedback/JobPanel";
import { Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/fields";
import { Panel } from "@/components/ui/layout";
import type { HierarchicalTraceResult } from "@/lib/api/types";
import { useStoredJob } from "@/lib/api/useStoredJob";
import { CLUSTER_SLOTS, clusterStyle, seriesColor } from "@/lib/colors";
import { palette } from "@/lib/theme";
import { formatNumber } from "@/lib/format";
import { Controls } from "./Controls";
import { dataOf, SimChart, useSimulatorData, useTracePositions, type SimulatorProps } from "./shared";
import { usePlayback } from "./usePlayback";

function Player({ result, request }: { result: HierarchicalTraceResult; request: object }) {
  const { trace, context, points } = result;
  const playback = usePlayback(trace.steps.length + 1, 1100);
  const positions = useTracePositions(request, points);
  if (!positions.coordinates) return positions.status;

  const at = positions.coordinates;
  const n = at.length;
  const step = playback.step === 0 ? null : trace.steps[playback.step - 1]!;
  const labels = step ? step.labels_after : trace.initial_labels;
  const clusters = n - playback.step;
  const rowNumber = (i: number) => context.row_indices[i]! + 1;

  // While there are many clusters only the latest merge stands out; with few, every cluster does.
  const byCluster = clusters <= CLUSTER_SLOTS;
  const sizes = new Map<number, number>();
  for (const label of labels) sizes.set(label, (sizes.get(label) ?? 0) + 1);
  const merged = new Set(step?.members ?? []);
  const style = (i: number) => {
    if (byCluster) return { color: clusterStyle(labels[i]!).color, symbol: clusterStyle(labels[i]!).symbol2d };
    if (merged.has(i)) return { color: palette().merging, symbol: "diamond" };
    return (sizes.get(labels[i]!) ?? 1) > 1 ? { color: seriesColor(), symbol: "circle" } : { color: palette().noise, symbol: "circle-open" };
  };
  const scatter = {
    type: "scatter",
    mode: "text+markers",
    x: at.map((p) => p[0]!),
    y: at.map((p) => p[1]!),
    customdata: at.map((_, i) => i),
    text: at.map((_, i) => String(rowNumber(i))),
    textposition: "top center",
    textfont: { size: 10, color: palette().muted },
    hovertemplate: "Row %{text}<extra></extra>",
    marker: { size: 11, color: at.map((_, i) => style(i).color), symbol: at.map((_, i) => style(i).symbol) },
  } as Data;

  const drawn = trace.dendrogram;
  const height = step?.height ?? 0;
  const links = (applied: boolean): Data => {
    const chosen = drawn.dcoord
      .map((d, i) => [d, i] as const)
      .filter(([d]) => (Math.max(...d) <= height * (1 + 1e-12)) === applied);
    return {
      type: "scatter",
      mode: "lines",
      x: chosen.flatMap(([, i]) => [...drawn.icoord[i]!, null]) as number[],
      y: chosen.flatMap(([d]) => [...d, null]) as number[],
      line: { color: applied ? palette().ink : palette().linkFaint, width: applied ? 2 : 1 },
      hoverinfo: "skip",
    };
  };
  const axisNames = at.map((_, i) => `r${rowNumber(i)}`);

  return (
    <div className="space-y-4">
      <Panel title={`${clusters} cluster${clusters === 1 ? "" : "s"}`}>
        <Controls playback={playback} />
        <p role="status" className="my-3 min-h-10">
          {step
            ? `Merge ${playback.step}: two clusters join at distance ${formatNumber(step.height)}, forming rows ${step.members.map(rowNumber).join(", ")}.`
            : "Every observation starts as its own cluster."}{" "}
          Cutting the tree here gives {clusters} cluster{clusters === 1 ? "" : "s"}.
        </p>
        <p className="mb-2 font-mono text-xs text-cyan">{trace.formula}</p>
        <SimChart label="Hierarchical simulator" traces={[scatter]} equal={positions.exact} />
        <p className="mt-2 text-xs text-muted">
          {positions.note}{" "}
          {byCluster ? "Colour and shape show the current clusters." : "The latest merge is highlighted; grey rings are still alone."}
        </p>
      </Panel>
      <Panel title="Dendrogram so far">
        <Chart
          label="Simulator dendrogram"
          height={300}
          data={[links(false), links(true)]}
          layout={{
            showlegend: false,
            xaxis: {
              tickvals: drawn.leaf_nodes.map((_, i) => 5 + 10 * i),
              ticktext: drawn.leaf_nodes.map((node) => String(rowNumber(node))),
              tickangle: -90,
              showgrid: false,
              zeroline: false,
            },
            yaxis: { title: { text: "merge distance" }, rangemode: "tozero" },
            shapes: step ? [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: height, y1: height, line: { color: palette().accent, width: 1 } }] : [],
          }}
        />
      </Panel>
      <Panel title="Pairwise distances between observations">
        <Chart
          label="Distance matrix"
          height={420}
          data={[
            {
              type: "heatmap",
              z: trace.distances,
              x: axisNames,
              y: axisNames,
              colorscale: palette().distances,
              hovertemplate: "%{y} to %{x}: %{z:.3f}<extra></extra>",
            },
          ]}
          layout={{ yaxis: { autorange: "reversed" } }}
        />
      </Panel>
    </div>
  );
}

export function HierarchicalSimulator({ data, rows }: SimulatorProps) {
  const [linkage, setLinkage] = useState("ward");
  const [metric, setMetric] = useState("euclidean");
  const sim = useSimulatorData(data, rows, "max_rows_hierarchical_simulator", 30);
  const task = useStoredJob(`learn:${data.dataset_id}:hierarchical`, "/api/simulations/hierarchical", "hierarchical_trace");
  const body = { ...sim.request, params: { n_clusters: 1, linkage, metric: linkage === "ward" ? "euclidean" : metric } };

  return (
    <div className="space-y-4">
      <Panel title="Simulator settings">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="Simulator linkage">
            {(props) => (
              <Select {...props} value={linkage} onChange={(e) => setLinkage(e.target.value)}>
                <option value="ward">Ward</option>
                <option value="complete">Complete</option>
                <option value="average">Average</option>
                <option value="single">Single</option>
              </Select>
            )}
          </Field>
          <Field label="Simulator distance" hint={linkage === "ward" ? "Ward works only with Euclidean distance." : undefined}>
            {(props) => (
              <Select {...props} disabled={linkage === "ward"} value={linkage === "ward" ? "euclidean" : metric} onChange={(e) => setMetric(e.target.value)}>
                <option value="euclidean">Euclidean</option>
                <option value="manhattan">Manhattan</option>
                <option value="cosine">Cosine</option>
              </Select>
            )}
          </Field>
        </div>
        <div className="mt-3">{sim.control}</div>
        <Button className="mt-3" disabled={task.running} onClick={() => task.run(body)}>
          Record a run
        </Button>
        {task.result && task.isStale(body) && (
          <p role="status" className="mt-2 text-warning">The recording below is from earlier settings.</p>
        )}
      </Panel>
      <JobPanel task={task} />
      {task.result && (
        <>
          <Warnings items={task.result.context.warnings} />
          <Player key={task.stored!.jobId} result={task.result} request={dataOf(task.stored!.body)} />
        </>
      )}
    </div>
  );
}
