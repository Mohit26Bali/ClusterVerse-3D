/**
 * Cluster identity. In a scatter plot only the first three hues stay apart for every reader, so
 * each slot also has its own marker shape, a number label and a legend entry. Colour is never
 * the only cue. Hues come from the active theme (lib/theme.ts).
 */
import { palette } from "./theme";

export const CLUSTER_SLOTS = 8;
export const NOISE = -1;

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

export interface ClusterStyle {
  color: string;
  symbol2d: string;
  symbol3d: string;
  name: string;
}

/** Style follows the cluster id, so filtering or highlighting never repaints clusters. */
export function clusterStyle(id: number): ClusterStyle {
  const colors = palette();
  if (id === NOISE) {
    return { color: colors.noise, symbol2d: "x-thin-open", symbol3d: "x", name: "Noise" };
  }
  const name = `Cluster ${id}`;
  if (id >= CLUSTER_SLOTS) {
    return { color: colors.other, symbol2d: "circle-open", symbol3d: "circle-open", name };
  }
  return {
    color: colors.clusters[id]!,
    symbol2d: SYMBOLS_2D[id]!,
    symbol3d: SYMBOLS_3D[id]!,
    name,
  };
}

/** The single colour for charts with one series. */
export const seriesColor = () => palette().clusters[0]!;
