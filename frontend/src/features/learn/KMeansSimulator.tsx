import type { Data } from "plotly.js";
import { useState } from "react";
import { LineChart } from "@/components/charts/basic";
import { JobPanel } from "@/components/feedback/JobPanel";
import { Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/fields";
import { Panel, Table } from "@/components/ui/layout";
import type { KMeansTraceResult } from "@/lib/api/types";
import { useStoredJob } from "@/lib/api/useStoredJob";
import { clusterStyle } from "@/lib/colors";
import { palette } from "@/lib/theme";
import { formatNumber } from "@/lib/format";
import { Controls } from "./Controls";
import { describeKmeansFrame, STOP_REASONS } from "./replay";
import { NumberField, SimChart, useSimulatorData, type SimulatorProps } from "./shared";
import { usePlayback } from "./usePlayback";

function Player({ result }: { result: KMeansTraceResult }) {
  const { trace, context } = result;
  const playback = usePlayback(trace.frames.length);
  const [selected, setSelected] = useState<number | null>(null);
  const frame = trace.frames[playback.step]!;
  const positions = trace.projection.points as number[][];
  const centroids = trace.projection.centroids[playback.step] as number[][];
  const rowName = (i: number) => `Row ${context.row_indices[i]! + 1}`;
  const ids = centroids.map((_, k) => k);

  const groups: Data[] = [-1, ...ids].map((id) => {
    const members = positions.map((_, i) => i).filter((i) => (frame.labels ? frame.labels[i] === id : id === -1));
    const style = clusterStyle(id);
    return {
      type: "scatter",
      mode: "markers",
      x: members.map((i) => positions[i]![0]!),
      y: members.map((i) => positions[i]![1]!),
      customdata: members,
      text: members.map((i) => `${rowName(i)} · ${id === -1 ? "unassigned" : style.name}`),
      hovertemplate: "%{text}<extra></extra>",
      marker:
        id === -1
          ? { color: palette().noise, size: 8, symbol: "circle-open" }
          : { color: style.color, size: 8, symbol: style.symbol2d },
    } as Data;
  });
  const history = trace.projection.centroids.slice(0, playback.step + 1) as number[][][];
  const trails: Data[] = ids.map((k) => ({
    type: "scatter",
    mode: "lines",
    x: history.map((c) => c[k]![0]!),
    y: history.map((c) => c[k]![1]!),
    line: { color: clusterStyle(k).color, width: 2 },
    hoverinfo: "skip",
  }));
  const stars = {
    type: "scatter",
    mode: "text+markers",
    x: centroids.map((c) => c[0]!),
    y: centroids.map((c) => c[1]!),
    text: ids.map(String),
    textposition: "top right",
    textfont: { color: "#ffffff", size: 15 },
    hovertemplate: "Centroid %{text}<extra></extra>",
    marker: {
      symbol: "star-diamond",
      size: 18,
      color: ids.map((k) => clusterStyle(k).color),
      line: { color: "#ffffff", width: 2 },
    },
  } as Data;
  const distances = selected === null ? null : (frame.squared_distances?.[selected] ?? null);
  const spokes: Data[] =
    selected !== null && distances
      ? ids.map((k) => ({
          type: "scatter",
          mode: "lines",
          x: [positions[selected]![0]!, centroids[k]![0]!],
          y: [positions[selected]![1]!, centroids[k]![1]!],
          line: { color: palette().ink, width: frame.labels?.[selected] === k ? 2 : 0.75 },
          hoverinfo: "skip",
        }))
      : [];
  const inertia = trace.frames.map((f, i) => (i <= playback.step ? f.inertia : null));

  return (
    <div className="space-y-4">
      <Panel title={`Lloyd’s algorithm, ${frame.phase === "initial" ? "starting state" : `iteration ${frame.iteration}`}`}>
        <Controls playback={playback} />
        <p role="status" className="my-3 min-h-10">
          {describeKmeansFrame(frame, trace.shift_threshold)}
        </p>
        <SimChart label="K-Means simulator" traces={[...trails, ...spokes, ...groups, stars]} onSelect={setSelected} />
        <ul className="mt-2 space-y-1 text-xs text-muted">
          {trace.projection.explained_variance_ratio && (
            <li>Drawn in a PCA view; distances are computed in all {context.features.length} features.</li>
          )}
          <li>Each step is a recorded state. Lines behind the stars are the centroids’ earlier positions.</li>
          <li>Click a point on an assignment step to compare its distances.</li>
        </ul>
        {selected !== null && distances && (
          <div className="mt-3">
            <Table
              caption={`Squared distances from ${rowName(selected)}`}
              head={["Centroid", "‖x − μ‖²", "Chosen"]}
              rows={distances.map((d, k) => [clusterStyle(k).name, formatNumber(d, 6), frame.labels?.[selected] === k ? "yes" : ""])}
            />
          </div>
        )}
      </Panel>
      <Panel title="Objective J at each recorded state">
        <LineChart label="Inertia during the run" x={trace.frames.map((_, i) => i + 1)} y={inertia} xTitle="step" yTitle="J" />
      </Panel>
      <Panel title="How this run ended">
        <p>
          {trace.iterations} iteration(s); stopped because {STOP_REASONS[trace.stop_reason]}.
        </p>
        <p className={trace.parity.matches ? "text-success" : "text-error"}>
          {trace.parity.matches
            ? "Check passed: scikit-learn reaches the same centroids and labels from the same starting centroids."
            : `Check failed: ${trace.parity.label_mismatches} label(s) differ from scikit-learn from the same start.`}
        </p>
        <p className="mt-1 text-xs text-muted">
          This is a single teaching run
          {trace.initial_rows ? ` started at rows ${trace.initial_rows.map((i) => context.row_indices[i]! + 1).join(", ")}` : ""}
          . The main result keeps the best of several starts, which scikit-learn does not expose step by step.
        </p>
      </Panel>
    </div>
  );
}

export function KMeansSimulator({ data, rows }: SimulatorProps) {
  const [k, setK] = useState(3);
  const [seed, setSeed] = useState(42);
  const [init, setInit] = useState("k-means++");
  const sim = useSimulatorData(data, rows, "max_rows_kmeans_simulator", 600);
  const task = useStoredJob(`learn:${data.dataset_id}:kmeans`, "/api/simulations/kmeans", "kmeans_trace");
  const valid = Number.isInteger(k) && k >= 1 && k <= 20 && Number.isInteger(seed) && seed >= 0;
  const body = valid ? { ...sim.request, params: { k, init, random_state: seed } } : null;

  return (
    <div className="space-y-4">
      <Panel title="Simulator settings">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <NumberField label="Simulator k" value={k} onChange={setK} min={1} max={20} hint="Up to 20." />
          <Field label="Starting centroids">
            {(props) => (
              <Select {...props} value={init} onChange={(e) => setInit(e.target.value)}>
                <option value="k-means++">k-means++ (greedy)</option>
                <option value="random">Random rows</option>
              </Select>
            )}
          </Field>
          <NumberField label="Simulator seed" value={seed} onChange={setSeed} min={0} />
        </div>
        <div className="mt-3">{sim.control}</div>
        <Button className="mt-3" disabled={!body || task.running} onClick={() => body && task.run(body)}>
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
          <Player key={task.stored!.jobId} result={task.result} />
        </>
      )}
    </div>
  );
}
