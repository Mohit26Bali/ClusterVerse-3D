/** Pure reconstruction of simulator states from the server's recorded events, and their wording. */
import type { DBSCANTraceResult, KMeansTraceResult } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";

export const UNASSIGNED = -1;

export type DBSCANEvent = DBSCANTraceResult["trace"]["events"][number];
export type KMeansFrame = KMeansTraceResult["trace"]["frames"][number];

/** Cluster of every row after the first `count` events. */
export function dbscanState(events: DBSCANEvent[], rows: number, count: number): number[] {
  const labels = new Array<number>(rows).fill(UNASSIGNED);
  for (const event of events.slice(0, count)) {
    if (event.cluster === null || event.cluster === undefined) continue;
    if (event.type === "start_cluster") labels[event.row] = event.cluster;
    for (const row of [...event.added_core, ...event.added_border]) labels[row] = event.cluster;
  }
  return labels;
}

export function describeDbscanEvent(event: DBSCANEvent, rowName: (i: number) => string, minSamples: number): string {
  const size = event.neighbours.length;
  const count = `${size} point(s) within ε, itself included`;
  if (event.type === "not_core") {
    return `${rowName(event.row)} has ${count}: fewer than ${minSamples}, so it is not core. It stays unassigned unless a cluster reaches it later.`;
  }
  if (event.type === "start_cluster") {
    return `${rowName(event.row)} has ${count}: at least ${minSamples}, so it is core and starts cluster ${event.cluster}.`;
  }
  const added = event.added_core.length + event.added_border.length;
  return added === 0
    ? `Expanding from core ${rowName(event.row)}: all its neighbours already belong to a cluster.`
    : `Expanding from core ${rowName(event.row)}: ${added} new member(s) of cluster ${event.cluster}, of which ${event.added_core.length} are core and will expand further.`;
}

export function describeKmeansFrame(frame: KMeansFrame, threshold: number): string {
  switch (frame.phase) {
    case "initial":
      return "Starting centroids are chosen. No point is assigned yet.";
    case "assign":
      return `Iteration ${frame.iteration}, assignment: each point joins its nearest centroid (smallest ‖x − μ‖²). J = ${formatNumber(frame.inertia, 6)}.`;
    case "update": {
      const moved = `Iteration ${frame.iteration}, update: each centroid moves to the mean of its points. Total squared movement ${formatNumber(frame.shift)} (stops at or below ${formatNumber(threshold)}). J = ${formatNumber(frame.inertia, 6)}.`;
      return frame.relocated.length
        ? `${moved} An empty cluster was given the point farthest from its centroid.`
        : moved;
    }
    default:
      return `Final assignment so that labels match the last centroids. J = ${formatNumber(frame.inertia, 6)}.`;
  }
}

export const STOP_REASONS: Record<KMeansTraceResult["trace"]["stop_reason"], string> = {
  labels_unchanged: "no assignment changed",
  shift_below_tolerance: "centroid movement fell below the tolerance",
  max_iter: "the iteration limit was reached, so convergence is not confirmed",
};
