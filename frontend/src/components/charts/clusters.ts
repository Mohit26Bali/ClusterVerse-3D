/** Pure construction of cluster scatter traces, kept separate so it can be tested. */
import type { Data } from "plotly.js";
import { clusterStyle, NOISE } from "@/lib/colors";
import { palette } from "@/lib/theme";

export const MAX_POINTS_3D = 20_000;
const MAX_LABELLED_CLUSTERS = 30;

export interface ScatterInput {
  coordinates: (number | null)[][];
  labels: number[];
  rowIndices: number[];
  axisLabels: string[];
  roles?: string[];
  centroids?: (number | null)[][] | null;
  highlight: number | null;
  /** Which style a cluster id takes, so that several runs can share colours. */
  colourOf?: (label: number) => number;
}

/** Evenly spaced indices, for display only. */
export function displayIndices(n: number, limit: number): number[] {
  if (n <= limit) return Array.from({ length: n }, (_, i) => i);
  return Array.from({ length: limit }, (_, i) => Math.floor((i * n) / limit));
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)]!;
}

export function clusterTraces(input: ScatterInput): { traces: Data[]; shown: number } {
  const { coordinates, labels, rowIndices, axisLabels, roles, centroids, highlight, colourOf } = input;
  const is3d = axisLabels.length === 3;
  const shown = displayIndices(labels.length, is3d ? MAX_POINTS_3D : labels.length);
  const groups = new Map<number, number[]>();
  for (const i of shown) {
    const group = groups.get(labels[i]!);
    if (group) group.push(i);
    else groups.set(labels[i]!, [i]);
  }
  const ids = [...groups.keys()].sort((a, b) => a - b);
  const hover = axisLabels.map((name, axis) => `${name}: %{${"xyz"[axis]}:.3f}`).join("<br>");

  const traces: Data[] = ids.map((id) => {
    const members = groups.get(id)!;
    const style = { ...clusterStyle(colourOf ? colourOf(id) : id), name: clusterStyle(id).name };
    const dimmed = highlight !== null && highlight !== id;
    const text = members.map(
      (i) => `Row ${rowIndices[i]! + 1}${roles ? ` · ${roles[i]}` : ""} · ${style.name}`,
    );
    const border = roles ? members.map((i) => (roles[i] === "border" ? 0.55 : 1)) : undefined;
    const base = {
      name: `${style.name} (${members.length.toLocaleString("en")})`,
      mode: "markers" as const,
      x: members.map((i) => coordinates[i]![0]!),
      y: members.map((i) => coordinates[i]![1]!),
      text,
      customdata: members,
      hovertemplate: `%{text}<br>${hover}<extra></extra>`,
    };
    const marker = {
      color: style.color,
      opacity: dimmed ? 0.12 : 0.9,
      size: is3d ? 4 : roles ? members.map((i) => (roles[i] === "core" ? 9 : 7)) : 8,
      line: { color: style.color, width: id === NOISE ? 1.5 : 0 },
    };
    return (
      is3d
        ? { ...base, type: "scatter3d", z: members.map((i) => coordinates[i]![2]!), marker: { ...marker, symbol: style.symbol3d } }
        : {
            ...base,
            type: "scattergl",
            marker: { ...marker, symbol: style.symbol2d, opacity: dimmed || !border ? marker.opacity : border },
          }
    ) as Data;
  });

  if (centroids && centroids.length > 0) {
    // A soft halo, in neon only, so the centroids read as the focus. Data points never glow, and
    // 3D has none: depth sorting turns it into a smudge.
    if (palette().glow && !is3d) {
      traces.push({
        type: "scatter",
        mode: "markers",
        x: centroids.map((c) => c[0]!),
        y: centroids.map((c) => c[1]!),
        hoverinfo: "skip",
        showlegend: false,
        marker: { color: palette().accent, opacity: 0.18, size: 24, line: { width: 0 } },
      } as Data);
    }
    traces.push({
      type: is3d ? "scatter3d" : "scatter",
      mode: "markers",
      name: "Centroids",
      x: centroids.map((c) => c[0]!),
      y: centroids.map((c) => c[1]!),
      ...(is3d ? { z: centroids.map((c) => c[2]!) } : {}),
      text: centroids.map((_, i) => `Centroid of cluster ${i}`),
      hovertemplate: `%{text}<br>${hover}<extra></extra>`,
      marker: { color: palette().ink, size: is3d ? 6 : 14, symbol: is3d ? "diamond-open" : "star-diamond-open", line: { color: palette().ink, width: 2 } },
    } as Data);
  }
  // Number labels at each cluster's median position: a second cue besides colour. They are
  // drawn last and set beside any centroid marker, so neither hides the other.
  const named = ids.filter((id) => id !== NOISE);
  if (named.length > 0 && named.length <= MAX_LABELLED_CLUSTERS) {
    const at = (axis: number) =>
      named.map((id) => median(groups.get(id)!.map((i) => coordinates[i]![axis]!)));
    traces.push({
      type: is3d ? "scatter3d" : "scatter",
      mode: "text",
      x: at(0),
      y: at(1),
      ...(is3d ? { z: at(2) } : {}),
      text: named.map(String),
      textposition: centroids?.length ? "top right" : "middle center",
      textfont: { color: "#ffffff", size: 16, shadow: `0 0 4px ${palette().labelShadow}, 0 0 4px ${palette().labelShadow}` },
      hoverinfo: "skip",
      showlegend: false,
    } as Data);
  }

  return { traces, shown: shown.length };
}
