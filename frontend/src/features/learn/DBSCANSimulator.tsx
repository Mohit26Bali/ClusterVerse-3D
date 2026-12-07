import type { Data } from "plotly.js";
import { useState } from "react";
import { JobPanel } from "@/components/feedback/JobPanel";
import { Warnings } from "@/components/feedback/messages";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/fields";
import { Panel } from "@/components/ui/layout";
import type { DBSCANTraceResult } from "@/lib/api/types";
import { useStoredJob } from "@/lib/api/useStoredJob";
import { clusterStyle } from "@/lib/colors";
import { palette } from "@/lib/theme";
import { formatNumber } from "@/lib/format";
import { Controls } from "./Controls";
import { dbscanState, describeDbscanEvent, UNASSIGNED } from "./replay";
import { dataOf, NumberField, SimChart, useSimulatorData, useTracePositions, type SimulatorProps } from "./shared";
import { usePlayback } from "./usePlayback";

interface Settings {
  eps: number;
  min_samples: number;
  metric: string;
}

function Player({ result, request, settings }: { result: DBSCANTraceResult; request: object; settings: Settings }) {
  const { trace, context, points } = result;
  const playback = usePlayback(trace.events.length + 1, 700);
  const positions = useTracePositions(request, points);
  if (!positions.coordinates) return positions.status;

  const at = positions.coordinates;
  const labels = dbscanState(trace.events, at.length, playback.step);
  const event = playback.step === 0 ? null : trace.events[playback.step - 1]!;
  const done = playback.step === playback.last;
  const rowName = (i: number) => `row ${context.row_indices[i]! + 1}`;
  const radius = positions.exact && settings.metric === "euclidean" && event ? settings.eps : null;

  const ids = [...new Set(labels)].sort((a, b) => a - b);
  const groups: Data[] = ids.map((id) => {
    const members = labels.map((_, i) => i).filter((i) => labels[i] === id);
    const style = clusterStyle(id);
    const status = (i: number) =>
      id === UNASSIGNED ? (done ? "noise" : "unassigned") : `${style.name}, ${trace.is_core[i] ? "core" : "border"}`;
    return {
      type: "scatter",
      mode: "markers",
      x: members.map((i) => at[i]![0]!),
      y: members.map((i) => at[i]![1]!),
      customdata: members,
      text: members.map((i) => `${rowName(i)} · ${status(i)}`),
      hovertemplate: "%{text}<extra></extra>",
      marker:
        id === UNASSIGNED
          ? { color: palette().noise, size: 8, symbol: done ? "x-thin-open" : "circle-open", line: { color: palette().noise, width: 1.5 } }
          : { color: style.color, symbol: style.symbol2d, size: members.map((i) => (trace.is_core[i] ? 10 : 7)) },
    } as Data;
  });
  const ring = (rows: number[], size: number, width: number) =>
    ({
      type: "scatter",
      mode: "markers",
      x: rows.map((i) => at[i]![0]!),
      y: rows.map((i) => at[i]![1]!),
      hoverinfo: "skip",
      marker: { symbol: "circle-open", size, color: "#ffffff", line: { color: "#ffffff", width } },
    }) as Data;
  const focus = event ? [ring(event.neighbours, 14, 1), ring([event.row], 22, 2.5)] : [];

  return (
    <Panel title={done ? "Finished" : "Cluster expansion"}>
      <Controls playback={playback} />
      <p role="status" className="my-3 min-h-10">
        {event
          ? describeDbscanEvent(event, rowName, settings.min_samples)
          : "No point has been visited. Rows are considered in order."}
        {done && ` Done: ${labels.filter((l) => l === UNASSIGNED).length} point(s) were never reached and are noise.`}
      </p>
      <SimChart
        label="DBSCAN simulator"
        traces={[...groups, ...focus]}
        equal={positions.exact}
        layout={{
          shapes:
            radius !== null && event
              ? [
                  {
                    type: "circle",
                    x0: at[event.row]![0]! - radius,
                    x1: at[event.row]![0]! + radius,
                    y0: at[event.row]![1]! - radius,
                    y1: at[event.row]![1]! + radius,
                    line: { color: palette().ink, width: 1 },
                  },
                ]
              : [],
        }}
      />
      <ul className="mt-2 space-y-1 text-xs text-muted">
        <li>{positions.note}</li>
        <li>The large ring is the point being examined; small rings are its ε-neighbours. Core points are drawn larger.</li>
        {radius !== null && <li>The circle has radius ε = {formatNumber(radius)}.</li>}
        <li className={trace.matches_reference ? "text-success" : "text-error"}>
          {trace.matches_reference
            ? "Check passed: the final labels equal scikit-learn’s."
            : "Check failed: the final labels differ from scikit-learn’s."}
        </li>
      </ul>
    </Panel>
  );
}

export function DBSCANSimulator({ data, rows }: SimulatorProps) {
  const [eps, setEps] = useState(0.5);
  const [minSamples, setMinSamples] = useState(5);
  const [metric, setMetric] = useState("euclidean");
  const sim = useSimulatorData(data, rows, "max_rows_dbscan_simulator", 300);
  const task = useStoredJob(`learn:${data.dataset_id}:dbscan`, "/api/simulations/dbscan", "dbscan_trace");
  const valid = eps > 0 && Number.isInteger(minSamples) && minSamples >= 1;
  const body = valid ? { ...sim.request, params: { eps, min_samples: minSamples, metric } } : null;
  const recorded = task.stored ? (JSON.parse(task.stored.body) as { params: Settings }) : null;

  return (
    <div className="space-y-4">
      <Panel title="Simulator settings">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <NumberField label="Simulator ε" value={eps} onChange={setEps} min={0} step="any" />
          <NumberField label="Simulator minimum samples" value={minSamples} onChange={setMinSamples} min={1} />
          <Field label="Simulator distance">
            {(props) => (
              <Select {...props} value={metric} onChange={(e) => setMetric(e.target.value)}>
                <option value="euclidean">Euclidean</option>
                <option value="manhattan">Manhattan</option>
                <option value="cosine">Cosine</option>
              </Select>
            )}
          </Field>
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
      {task.result && recorded && (
        <>
          <Warnings items={task.result.context.warnings} />
          <Player key={task.stored!.jobId} result={task.result} request={dataOf(task.stored!.body)} settings={recorded.params} />
        </>
      )}
    </div>
  );
}
