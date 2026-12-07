/**
 * Cluster identity. The hues are a validated dark-surface categorical set, but in a scatter
 * plot only the first three stay apart for every reader, so each slot also has its own
 * marker shape, a number label and a legend entry. Colour is never the only cue.
 */
export const CLUSTER_COLORS = [
  "#338ced",
  "#e76624",
  "#00a888",
  "#d28e05",
  "#e24d8b",
  "#0aac23",
  "#9887ef",
  "#eb6263",
] as const;

const SYMBOLS_2D = [
  "circle",
  "square",
  "diamond",
  "triangle-up",
  "cross",
  "triangle-down",
  "star",
  "hexagon",
] as const;

/** The 3D renderer supports a smaller set of shapes. */
const SYMBOLS_3D = [
  "circle",
  "square",
  "diamond",
  "cross",
  "circle-open",
  "square-open",
  "diamond-open",
  "x",
] as const;

export const NOISE_COLOR = "#6b7280";
export const OTHER_COLOR = "#a3acc2";
export const NOISE = -1;

export interface ClusterStyle {
  color: string;
  symbol2d: string;
  symbol3d: string;
  name: string;
}

/** Style follows the cluster id, so filtering or highlighting never repaints clusters. */
export function clusterStyle(id: number): ClusterStyle {
  if (id === NOISE) {
    return { color: NOISE_COLOR, symbol2d: "x-thin-open", symbol3d: "x", name: "Noise" };
  }
  const name = `Cluster ${id}`;
  if (id >= CLUSTER_COLORS.length) {
    return { color: OTHER_COLOR, symbol2d: "circle-open", symbol3d: "circle-open", name };
  }
  return {
    color: CLUSTER_COLORS[id]!,
    symbol2d: SYMBOLS_2D[id]!,
    symbol3d: SYMBOLS_3D[id]!,
    name,
  };
}

/** Diverging blue ↔ red with a neutral midpoint, for correlations. */
export const DIVERGING: [number, string][] = [
  [0, "#eb6263"],
  [0.5, "#383838"],
  [1, "#338ced"],
];

export const SERIES = CLUSTER_COLORS[0];
